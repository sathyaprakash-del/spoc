"""channel_telecast: two weeks of back-to-back telecast, viewing hours that add up to the month's share, and the best title."""

from datetime import date, datetime, timedelta
from pathlib import Path

from data.channel_telecast import DAYS, best, telecast  # noqa: E402


def _t(
    tid: str, kind: str, minutes: int, series: str = "", ep: str = ""
) -> dict[str, str]:
    return {
        "title_id": tid,
        "title": f"Title {tid}",
        "kind": kind,
        "series_id": series,
        "episode_no": ep,
        "genre": "drama",
        "duration_min": str(minutes),
    }


def test_the_channel_plays_back_to_back_for_the_whole_period_without_a_24_hour_restart_and_series_in_order() -> (
    None
):
    titles = [_t(f"F{i}", "film", 100) for i in range(40)] + [
        _t(f"E{i}", "episode", 30, "S1", str(i)) for i in range(1, 13)
    ]  # 40 films and a series of 12 episodes
    airs = telecast(
        titles, {t["title_id"]: 3000.0 for t in titles}, date(2026, 12, 6), seed=1
    )
    first = (date(2026, 12, 6) - timedelta(days=DAYS - 1)).isoformat()
    assert (
        airs[0]["date"] == first
        and airs[0]["start"] == "00:00"
        and airs[-1]["date"] == "2026-12-06"
        and airs[-1]["end"] == "00:00"
    )
    assert all(
        a["end"] == b["start"]
        for a, b in zip(airs, airs[1:], strict=False)
        if a["date"] == b["date"]
    )  # no gaps inside a day
    last_end: dict[str, datetime] = {}
    for a in airs:
        title_id = a["title_id"]
        duration = a["duration_min"]
        assert isinstance(title_id, str) and isinstance(duration, (int, float, str))
        start = datetime.fromisoformat(f"{a['date']}T{a['start']}")
        assert title_id not in last_end or start - last_end[title_id] >= timedelta(
            hours=24
        )
        last_end[title_id] = start + timedelta(minutes=float(duration))
    played = []
    for airing in airs:
        if airing["series_id"] == "S1":
            number = airing["episode_no"]
            assert isinstance(number, (str, int))
            played.append(int(number))
    assert played == [
        i % 12 + 1 for i in range(len(played))
    ]  # episode 1, 2, ... 12, then 1 again


def test_a_popular_title_plays_more_often_than_a_resting_one_and_more_airings_mean_more_hours() -> (
    None
):
    titles = [_t(f"F{i}", "film", 100) for i in range(20)]
    monthly = {t["title_id"]: 1000.0 for t in titles} | {
        "F0": 500000.0
    }  # one film is hugely popular
    airs = telecast(titles, monthly, date(2026, 12, 6), seed=3)
    plays = {
        t["title_id"]: sum(a["title_id"] == t["title_id"] for a in airs) for t in titles
    }
    assert plays["F0"] == max(plays.values()) and min(plays.values()) < max(
        plays.values()
    )  # the rotation is not a fixed loop
    hours = dict.fromkeys(plays, 0.0)
    for airing in airs:
        title_id = airing["title_id"]
        viewing_hours = airing["viewing_hours"]
        assert isinstance(title_id, str) and isinstance(viewing_hours, (int, float))
        hours[title_id] += viewing_hours
    assert hours["F0"] == max(hours.values())


def test_best_picks_the_title_with_the_most_summed_hours() -> None:
    history = [
        {"title_id": "A", "title": "A", "kind": "film", "viewing_hours": 5.0},
        {"title_id": "B", "title": "B", "kind": "film", "viewing_hours": 4.0},
        {"title_id": "B", "title": "B", "kind": "film", "viewing_hours": 4.0},
        {"title_id": "C", "title": "C", "kind": "episode", "viewing_hours": 99.0},
    ]
    assert best(history, lambda h: h["kind"] == "film") == ("B", 8.0)
    assert best(history, lambda h: h["kind"] == "movie") == ("", 0.0)


def test_demand_makes_prime_time_and_weekends_count_for_more() -> None:
    import json
    from datetime import datetime

    from data.channel_telecast import demand_factor

    demand = json.loads(
        (
            Path(__file__).resolve().parent.parent / "data/out/in/time_demand.json"
        ).read_text()
    )
    weekday_night = demand_factor(
        demand, "film", datetime(2026, 12, 1, 1, 0), datetime(2026, 12, 1, 3, 0)
    )  # Tuesday, late night
    weekday_prime = demand_factor(
        demand, "film", datetime(2026, 12, 1, 19, 30), datetime(2026, 12, 1, 21, 30)
    )
    weekend_prime = demand_factor(
        demand, "film", datetime(2026, 12, 5, 19, 30), datetime(2026, 12, 5, 21, 30)
    )  # Saturday
    assert (
        weekday_night < 1 < weekday_prime
        and abs(weekend_prime / weekday_prime - 1.3) < 1e-9
    )
    split = demand_factor(
        demand, "film", datetime(2026, 12, 1, 18, 0), datetime(2026, 12, 1, 20, 0)
    )  # one hour evening, one prime
    assert (
        abs(
            split
            - (1.2 + 2.2)
            / 2
            / (
                sum(
                    h
                    for h in [0.25] * 5
                    + [0.5] * 4
                    + [0.7] * 3
                    + [0.9] * 4
                    + [1.2] * 3
                    + [2.2] * 4
                    + [0.8]
                )
                / 24
            )
        )
        < 1e-9
    )
    assert (
        demand_factor(None, "film", datetime(2026, 12, 1), datetime(2026, 12, 1, 2))
        == 1.0
    )  # no demand file: every hour counts the same
