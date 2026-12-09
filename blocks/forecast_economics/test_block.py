from __future__ import annotations

from contract.block import make_context
from contract.store import Store

from .block import ForecastEconomics, ForecastInput


def _store() -> Store:
    store = Store()
    store.load_rows(
        "raw.costs",
        [
            {"key": "impressions_per_viewing_hour", "value": 10},
            {"key": "ad_minutes_per_hour", "value": 6},
            {"key": "prep_cost_per_hour_cold", "value": 100},
            {"key": "prep_cost_per_hour_warm", "value": 50},
            {"key": "stream_cost_per_channel_day", "value": 10},
        ],
    )
    store.load_rows(
        "raw.titles",
        [
            {"title_id": "T1", "duration_min": 120, "storage_tier": "cold"},
            {"title_id": "T2", "duration_min": 60, "storage_tier": "warm"},
            {"title_id": "T3", "duration_min": 90, "storage_tier": "warm"},
        ],
    )
    genres = [("T1", "sci-fi"), ("T2", "sci-fi"), ("T3", "drama")]
    store.write(
        "clean.title_genre",
        [
            {
                "title_id": t,
                "genre": g,
                "catalogue_genre": g,
                "confidence": 1.0,
                "method": "x",
            }
            for t, g in genres
        ],
    )
    # sci-fi in IN: T1 has 12 months of 43 h, T2 has one month of 4300 h -> sum 4816 / (12 * 2) = 200.67
    rows = [
        {
            "title_id": "T1",
            "genre": "sci-fi",
            "territory": "IN",
            "month": f"2025-{m:02d}",
            "viewing_hours": 43.0,
        }
        for m in range(1, 13)
    ]
    rows += [
        {
            "title_id": "T2",
            "genre": "sci-fi",
            "territory": "IN",
            "month": "2025-01",
            "viewing_hours": 4300.0,
        }
    ]
    store.load_rows("raw.viewing_monthly", rows)
    store.write("kpi.ad_latest", [{"genre": "sci-fi", "territory": "IN", "week": "2025-12-29", "fill_rate": 0.5, "cpm": 100.0},
                                  {"genre": "drama", "territory": "IN", "week": "2025-12-29", "fill_rate": 0.5, "cpm": 100.0}])  # fmt: skip
    store.load_rows(
        "raw.trends_weekly",
        [{"topic": "90s sci-fi", "territory": "IN", "week": "2025-12-29"}],
    )
    return store


def _inputs(title_ids: list[str], feasible: bool = True) -> ForecastInput:
    return ForecastInput.model_validate(
        {
            "as_of_date": "2026-01-01", "channels": [{"channel_id": "CH1", "territory": "IN", "theme": "90s sci-fi", "topic": "90s sci-fi",
                          "genres": ["sci-fi"], "uplift": 2.0, "title_ids": title_ids}],
            "plans": [{"channel_id": "CH1", "feasible": feasible, "slot_hours": 30.0, "reason": "ok" if feasible else "too short"}],
        }
    )  # fmt: skip


def test_formula_matches_a_hand_calculation() -> None:
    out = (
        ForecastEconomics()
        .run(_inputs(["T1", "T2"]), make_context(store=_store()))
        .output
    )
    mean = (12 * 43 + 4300) / (12 * 2)
    weekly = mean / 4.3 * 2.0
    revenue = 2 * weekly * 10 * 0.5 * 100 / 1000
    cost = 100 * 2 + 50 * 1 + 7 * 10
    r = out.results[0]
    assert abs(r.revenue - round(revenue, 2)) < 0.01
    assert r.cost == cost
    assert r.decision == "no_go"  # revenue is far below cost here


def test_go_needs_profit_and_a_working_schedule() -> None:
    store = _store()
    store.write(
        "kpi.ad_latest",
        [
            {
                "genre": "sci-fi",
                "territory": "IN",
                "week": "2025-12-29",
                "fill_rate": 1.0,
                "cpm": 100000.0,
            }
        ],
    )
    assert (
        ForecastEconomics()
        .run(_inputs(["T1", "T2"]), make_context(store=store))
        .output.results[0]
        .decision
        == "go"
    )
    blocked = (
        ForecastEconomics()
        .run(_inputs(["T1", "T2"], feasible=False), make_context(store=store))
        .output.results[0]
    )
    assert blocked.decision == "no_go" and blocked.reason == "too short"


def test_without_the_schedule_rule_a_short_channel_can_go() -> None:
    store = _store()
    store.write(
        "kpi.ad_latest",
        [
            {
                "genre": "sci-fi",
                "territory": "IN",
                "week": "2025-12-29",
                "fill_rate": 1.0,
                "cpm": 100000.0,
            }
        ],
    )
    ctx = make_context(store=store, settings={"require_schedule": False})
    assert (
        ForecastEconomics()
        .run(_inputs(["T1", "T2"], feasible=False), ctx)
        .output.results[0]
        .decision
        == "go"
    )
