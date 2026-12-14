"""film_tracker: what each usable film has done on air, and the two tools the agent calls."""

from datetime import date

from fastlib.film_tracker import film_record, fresh_films, track_record  # noqa: E402

SLOTS = [
    {"name": "day", "from": 0, "to": 19},
    {"name": "prime time", "from": 19, "to": 23},
    {"name": "night", "from": 23, "to": 24},
]
FILMS = {
    t: {
        "title": f"Film {t}",
        "year": "2000",
        "genre": "drama",
        "duration_min": "120",
        "theme": th,
        "in_plan": "yes",
    }
    for t, th in (("A", "death"), ("B", "death"), ("C", "casteism"))
}


def _air(
    tid: str, day: str, start: str, end: str, hours: float, kind: str = "film"
) -> dict[str, str]:
    return {
        "title_id": tid,
        "date": day,
        "start": start,
        "end": end,
        "viewing_hours": str(hours),
        "kind": kind,
    }


HISTORY = [
    _air("A", "2026-12-05", "19:30", "21:30", 300.0),  # a Saturday, in prime time
    _air("A", "2026-11-26", "10:00", "12:00", 100.0),  # a Thursday, in the day
    _air(
        "B", "2026-11-20", "22:00", "00:00", 80.0
    ),  # a Friday, one hour prime time and one hour night
    _air(
        "A", "2026-12-01", "08:00", "09:00", 999.0, kind="episode"
    ),  # an episode is not a film record
]


def test_each_film_gets_its_airings_hours_last_aired_and_best_daypart() -> None:
    rows = {
        r["title_id"]: r for r in track_record(FILMS, HISTORY, SLOTS, date(2026, 12, 6))
    }
    a = rows["A"]
    assert (
        a["airings"],
        a["hours"],
        a["avg_hours_per_airing"],
        a["last_aired"],
        a["first_aired"],
        a["days_since"],
    ) == ("2", "400.0", "200.0", "2026-12-05", "2026-11-26", "1")
    assert (
        a["weekend_airings"],
        a["weekday_airings"],
        a["weekend_peak_airings"],
        a["best_daypart"],
    ) == ("1", "1", "1", "prime time")
    assert (
        rows["B"]["best_daypart"] in ("prime time", "night")
        and rows["B"]["weekend_airings"] == "0"
        and rows["B"]["days_since"] == "16"
    )
    assert (
        rows["C"]["airings"] == "0"
        and rows["C"]["last_aired"] == ""
        and rows["C"]["days_since"] == ""
    )  # never aired


def test_fresh_films_are_those_not_aired_for_enough_days_and_never_aired_counts() -> (
    None
):
    rows = track_record(FILMS, HISTORY, SLOTS, date(2026, 12, 6))
    assert [r["title_id"] for r in fresh_films(rows, 14)] == [
        "B",
        "C",
    ]  # B was last aired 16 days ago, C never
    assert [r["title_id"] for r in fresh_films(rows, 14, "casteism")] == ["C"]
    assert [r["title_id"] for r in fresh_films(rows, 1)] == [
        "A",
        "B",
        "C",
    ]  # best average hours first, never aired last
    record = film_record(rows, "A")
    assert record is not None and record["title"] == "Film A"
    assert film_record(rows, "Z") is None
