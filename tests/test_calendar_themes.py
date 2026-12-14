from datetime import date

from fastlib import calendar_themes as ct  # noqa: E402


def ev(
    i: str, d: str, kind: str, lang: str = "ta", state: str = "IN-TN", end: str = ""
) -> dict[str, str]:
    return {
        "event_id": i,
        "date": d,
        "end_date": end,
        "name": i,
        "kind": kind,
        "language": lang,
        "state": state,
    }


EVENTS = [
    ev("Xmas", "2026-12-25", "festival", "all", "all"),
    ev("Awards", "2027-02-20", "ceremony", "all", "all"),
    ev("Sankranti", "2027-01-14", "festival", "te", "IN-AP", "2027-01-16"),
    ev("Far", "2030-01-01", "national", "all", "all"),
]
FIRST = date(2026, 12, 13)


def test_one_row_for_each_kind_in_the_window_with_the_source_by_how_near() -> None:
    rows = ct.calendar_rows(EVENTS, FIRST, 12, 14, 3, 21)
    got = {r["theme"]: r for r in rows}
    assert set(got) == {"festival", "ceremony"}  # the 2030 event is outside the window
    assert (
        got["festival"]["source"] == "event" and got["ceremony"]["source"] == "predict"
    )
    assert got["festival"]["rank"] == "21" and got["ceremony"]["rank"] == "22"
    assert got["ceremony"]["windows"] == "2027-02-17..2027-02-20"


def test_a_calendar_theme_is_live_only_for_events_of_the_channels_own_language_and_state() -> (
    None
):
    tamil = {"language": "ta", "state": "IN-TN"}
    assert ct.live_kinds(EVENTS, tamil, date(2026, 12, 20), date(2026, 12, 26), 3) == {
        "festival"
    }
    assert (
        ct.live_kinds(EVENTS, tamil, date(2026, 12, 13), date(2026, 12, 19), 3) == set()
    )  # the lead-up starts 22 Dec
    assert (
        ct.live_kinds(EVENTS, tamil, date(2027, 1, 14), date(2027, 1, 16), 3) == set()
    )  # Sankranti is Telugu
    telugu = {"language": "te", "state": "IN-AP"}
    assert ct.live_kinds(EVENTS, telugu, date(2027, 1, 10), date(2027, 1, 16), 3) == {
        "festival"
    }


def test_a_live_calendar_theme_is_planned_first_and_a_dead_one_is_not_planned_at_all() -> (
    None
):
    from fastlib import schedule_pool as sp

    stage2 = [
        {"rank": "1", "theme": "death", "final": "keep", "source": "trends"},
        {"rank": "21", "theme": "festival", "final": "keep", "source": "event"},
    ]
    hours = {"death": 60.0, "festival": 50.0}
    live = sp.choose_plan(stage2, hours, 1, 0.2, live={"festival"})
    dead = sp.choose_plan(stage2, hours, 2, 0.2, live=set())
    assert [a["theme"] for a in live["accepted"]] == ["festival"]
    assert [a["theme"] for a in dead["accepted"]] == ["death"]
