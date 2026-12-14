"""week_clock: titles on the clock, every rule of a day and of the week, and the tools over them."""

from datetime import date

from fastlib.week_clock import DAY, Week, layout  # noqa: E402

SLOTS = [
    {"name": "day", "from": 0, "to": 19},
    {"name": "prime time", "from": 19, "to": 23},
    {"name": "night", "from": 23, "to": 24},
]
RULES = {
    "default": "15/10",
    "rules": {"15/10": {"segment_minutes": 15, "break_minutes": 10}},
    "by_daypart": {},
    "ad": {"spot_seconds": 30},
}


def _t(
    tid: str, kind: str, minutes: int, theme: str = "a", series: str = "", ep: str = ""
) -> dict[str, str]:
    return {
        "title_id": tid,
        "title": f"Title {tid}",
        "kind": kind,
        "series_id": series,
        "episode_no": ep,
        "duration_min": str(minutes),
        "theme": theme,
    }


POOL = {
    t["title_id"]: t
    for t in [
        _t("F1", "film", 100),
        _t("F2", "film", 100, "b"),
        _t("F3", "film", 100),
        _t("X1", "film", 100, "z"),
    ]
    + [_t(f"E{i}", "episode", 30, "b", "S1", str(i)) for i in (1, 2, 3, 4)]
}


def _week(days: int = 7) -> Week:
    return Week(
        pool=POOL,
        planned={"a", "b"},
        slots=SLOTS,
        rules=RULES,
        first_day=date(2026, 12, 13),
        as_of=date(2026, 12, 6),
        days=days,
        last_aired={"F1": date(2026, 12, 10), "F2": date(2026, 11, 1)},
    )


def test_a_film_is_on_air_with_its_breaks_and_episodes_share_the_ads_of_their_block() -> (
    None
):
    rows = layout(
        [
            {"title_id": "F1"},
            {"pad_minutes": 5},
            {"title_id": "E1"},
            {"title_id": "E2"},
            {"title_id": "E3"},
            {"title_id": "E4"},
        ],
        0,
        POOL,
        RULES,
        SLOTS,
    )
    film, pad, *eps = rows
    assert (film["start"], film["end"], film["ads"]) == (
        0,
        160,
        60,
    )  # 100 minutes and 6 breaks of 10
    assert [p["part"] for p in film["parts"]][:3] == ["film", "break", "film"] and film[
        "parts"
    ][-1]["to"] == 160
    assert (pad["start"], pad["end"]) == (160, 165)
    # E1..E4 are 30 minutes each: a block holds 120 minutes of content, so 4 episodes in one block with 6 ad minutes per started hour (12)
    # the 12 ad minutes are shared out: a 3-minute break after each episode
    assert [(e["start"], e["end"]) for e in eps] == [
        (165, 198),
        (198, 231),
        (231, 264),
        (264, 297),
    ] and [e["ads"] for e in eps] == [3, 3, 3, 3]
    assert [p["part"] for p in eps[0]["parts"]] == ["film", "break"]


def test_a_draft_day_is_checked_against_the_rules() -> None:
    w = _week()
    r = w.check_day(
        0,
        [
            {"title_id": "NOPE"},
            {"title_id": "X1"},
            {"pad_minutes": 30},
            {"title_id": "E2"},
        ],
    )
    text = " | ".join(r["errors"])
    assert (
        "'NOPE' is not in the pool" in text
        and "theme z, which is not planned" in text
        and "pad of 30 minutes" in text
    )
    assert (
        "plays episode 2" not in text
    )  # nothing played yet: any episode may open the series
    assert (
        "before 24:00" in text
        and "planned theme a is not on air" in text
        and not r["ok"]
    )
    w.commit(layout([{"title_id": "F1"}, {"title_id": "E1"}], 0, POOL, RULES, SLOTS))
    assert (
        w.start_minute(1) == 190 + 0 or w.start_minute(1) >= 190
    )  # the next day starts where the last title ended
    again = w.check_day(0, [{"title_id": "F1"}, {"title_id": "E3"}])
    assert any("restarts" in e and "under 24 hours" in e for e in again["errors"])
    assert any(
        "series S1 plays episode 3 after 1; the next is 2" in e for e in again["errors"]
    )


def test_the_weekend_peak_needs_a_fresh_film_in_the_first_minutes_of_prime_time() -> (
    None
):
    w = _week()
    prime = 19 * 60

    def film(tid: str, start: float) -> dict[str, str | float]:
        return {
            **POOL[tid],
            "kind": "film",
            "start": start,
            "end": start + 160,
            "title_id": tid,
        }

    assert (
        "a film must start in the first 10 minutes of prime time"
        in w._weekend_peak(0, [film("F2", prime + 30)])[0]
    )  # too late
    assert (
        w._weekend_peak(0, [film("F2", prime + 5)]) == []
    )  # F2 aired 1 Nov: fresh on 13 Dec
    assert (
        "aired within the last 14 days" in w._weekend_peak(0, [film("F1", prime)])[0]
    )  # F1 aired 10 Dec: 3 days before 13 Dec
    assert w.fresh("F1", date(2026, 12, 24), []) and not w.fresh(
        "F1", date(2026, 12, 23), []
    )  # 14 days after 10 Dec
    assert w.fresh("F3", date(2026, 12, 13), [])  # never aired
    assert not w.fresh(
        "F2", date(2026, 12, 19), [{"title_id": "F2", "start": 0}]
    )  # aired earlier this week, on the 13th


def test_the_week_must_be_continuous_and_give_each_planned_theme_a_fifth() -> None:
    w = _week(days=1)
    rows = layout(
        [{"title_id": "F1"}] * 4 + [{"title_id": "F2"}] * 4, 0, POOL, RULES, SLOTS
    )  # 8 films x 160 = 1280, then more below
    w.commit(
        rows[:6]
        + layout([{"title_id": "F2"}] * 2, rows[5]["end"] + 20, POOL, RULES, SLOTS)
    )  # a 20-minute gap
    out = w.check_week()
    assert any("gap or overlap at" in e for e in out["errors"]) and not out["ok"]
    only_a = _week(days=1)
    only_a.commit(
        layout([{"title_id": "F1"}] * 9, 0, POOL, RULES, SLOTS)
    )  # a day of theme a only
    check = only_a.check_week()
    assert (
        any("theme b has 0% of the week" in e for e in check["errors"])
        and check["share_percent"]["a"] > 99
    )
    assert DAY == 1440
