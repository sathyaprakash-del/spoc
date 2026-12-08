from __future__ import annotations

from datetime import date, timedelta

from contract.block import make_context
from contract.store import Store

from .block import LoadKpis, LoadKpisInput


def _store() -> Store:
    store = Store()
    store.meta = {"as_of_date": "2026-01-14"}  # a Wednesday; its week starts 2026-01-12
    weeks = [date(2026, 1, 12) + timedelta(days=7 * k) for k in range(-13, 3)]
    trends = []
    for w in weeks:
        # 12 weeks up to 2026-01-12 are flat at 10, the latest one is 30; later weeks are ignored
        value = 30 if w == date(2026, 1, 12) else (999 if w > date(2026, 1, 14) else 10)
        trends.append(
            {
                "topic": "90s sci-fi",
                "territory": "IN",
                "week": w.isoformat(),
                "search_interest": value,
            }
        )
    store.load_rows("raw.trends_weekly", trends)
    store.load_rows(
        "raw.ad_demand_weekly",
        [
            {
                "genre": "sci-fi",
                "territory": "IN",
                "week": "2026-01-05",
                "fill_rate": 0.5,
                "cpm": 100.0,
            },
            {
                "genre": "sci-fi",
                "territory": "IN",
                "week": "2026-01-12",
                "fill_rate": 0.7,
                "cpm": 200.0,
            },
            {
                "genre": "sci-fi",
                "territory": "IN",
                "week": "2026-01-19",
                "fill_rate": 0.1,
                "cpm": 1.0,
            },
        ],
    )
    store.load_rows(
        "raw.viewing_monthly",
        [
            {
                "title_id": "T1",
                "genre": "sci-fi",
                "territory": "IN",
                "month": "2025-12",
                "viewing_hours": 10.0,
            }
        ],
    )
    return store


def test_uplift_uses_latest_week_on_or_before_as_of() -> None:
    store = _store()
    result = LoadKpis().run(LoadKpisInput(), make_context(store=store))
    row = store.query("SELECT latest, mean_window, uplift FROM kpi.topic_uplift")[0]
    assert row["latest"] == 30
    assert abs(row["mean_window"] - (11 * 10 + 30) / 12) < 1e-9
    assert abs(row["uplift"] - 30 / ((11 * 10 + 30) / 12)) < 1e-9
    assert result.output.launch_start == date(2026, 1, 21)
    assert result.output.launch_end == date(2026, 1, 27)
    assert result.output.trending_pairs == 1


def test_latest_ad_week_ignores_the_future() -> None:
    store = _store()
    LoadKpis().run(LoadKpisInput(), make_context(store=store))
    row = store.query("SELECT fill_rate, cpm FROM kpi.ad_latest")[0]
    assert (row["fill_rate"], row["cpm"]) == (0.7, 200.0)


def test_future_weeks_are_used_only_when_the_rule_is_off() -> None:
    store = _store()
    LoadKpis().run(
        LoadKpisInput(),
        make_context(store=store, settings={"ignore_future_weeks": False}),
    )
    assert store.query("SELECT latest FROM kpi.topic_uplift")[0]["latest"] == 999
    assert store.query("SELECT cpm FROM kpi.ad_latest")[0]["cpm"] == 1.0
