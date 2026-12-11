from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from contract.block import make_context
from contract.store import Store

from .block import ForecastIn, RecommendOutlook, RecommendOutlookInput, RightsIn

AS_OF = date(2026, 2, 1)  # launch week 8-14 Feb; month = March, quarter = April-June
FIRST = date(2026, 2, 15)  # outlook week 1
MONTHS = [f"2025-{m:02d}" for m in range(2, 13)] + ["2026-01"]
TITLES = [f"T{i:04d}" for i in range(1, 16)]  # 15 comedies, 112-minute slots: 28 h


def _store() -> Store:
    store = Store()
    store.load_rows(
        "raw.costs",
        [
            {"key": "impressions_per_viewing_hour", "value": 12},
            {"key": "ad_minutes_per_hour", "value": 6},
            {"key": "prep_cost_per_hour_cold", "value": 20},
            {"key": "prep_cost_per_hour_warm", "value": 10},
            {"key": "stream_cost_per_channel_day", "value": 100},
        ],
    )
    all_titles = [*TITLES, "T0099"]
    store.load_rows(
        "raw.titles",
        [
            {
                "title_id": t,
                "series_id": None,
                "episode_no": None,
                "kind": "film",
                "year": 1985,
                "genre": "drama",
                "cast": "A",
                "duration_min": 100,
                "synopsis": "x",
                "storage_tier": "warm" if i % 2 else "cold",
            }  # fmt: skip
            for i, t in enumerate(all_titles)
        ],
    )
    store.write(
        "clean.title_genre",
        [{"title_id": t, "genre": "comedy"} for t in all_titles],
    )
    store.load_rows(
        "raw.viewing_monthly",
        [
            {
                "title_id": t,
                "genre": "drama",
                "territory": "IT",
                "month": m,
                "viewing_hours": 1000.0,
            }
            for t in all_titles
            for m in MONTHS
        ],
    )
    store.load_rows(
        "raw.rights_queue", [{"title_id": t, "territory": "IT"} for t in all_titles]
    )
    store.load_rows(
        "raw.topics",
        [
            {
                "topic": "80s comedy",
                "genre": "comedy",
                "year_from": 1980,
                "year_to": 1989,
                "cast_member": None,
            }
        ],  # fmt: skip
    )
    store.write(
        "kpi.ad_latest",
        [
            {
                "genre": "comedy",
                "territory": "IT",
                "week": "2026-01-26",
                "fill_rate": 0.5,
                "cpm": 200.0,
            }
        ],
    )
    return store


def _forecasts(uplifts: dict[int, float]) -> list[ForecastIn]:
    return [
        ForecastIn(
            topic="80s comedy",
            territory="IT",
            week=k,
            week_start=FIRST + timedelta(days=7 * (k - 1)),
            week_end=FIRST + timedelta(days=7 * (k - 1) + 6),
            predicted_uplift=uplifts.get(k, 1.0),
            drivers=["event E007 on 2026-04-21"] if k == 10 else [],
        )
        for k in range(1, 27)
    ]


def _rights(cleared: list[str]) -> list[RightsIn]:
    rows = [RightsIn(title_id=t, territory="IT", rights="cleared", clause_refs=[f"C0001 §{t}"])
            for t in cleared]  # fmt: skip
    rows.append(RightsIn(title_id="T0099", territory="IT", rights="unclear"))
    return rows


def _run(uplifts: dict[int, float], cleared_by_week: dict[int, list[str]]) -> Any:
    weeks = {
        f"rights_w{k:02d}": _rights(cleared_by_week.get(k, [])) for k in range(1, 27)
    }
    inputs = RecommendOutlookInput(
        as_of_date=AS_OF,
        forecasts=_forecasts(uplifts),
        month_start=date(2026, 3, 1),
        month_end=date(2026, 3, 31),
        quarter_start=date(2026, 4, 1),
        quarter_end=date(2026, 6, 30),
        **weeks,
    )
    ctx = make_context(store=_store())
    return RecommendOutlook().run(inputs, ctx).output


# weeks 3-7 start in March (1, 8, 15, 22, 29 Mar); weeks 8-20 start in April-June


def test_month_and_quarter_pick_the_most_profitable_cleared_week() -> None:
    out = _run({4: 2.0, 10: 2.5}, {4: TITLES, 10: TITLES})
    month = next(r for r in out.recommendations if r.horizon == "month")
    quarter = next(r for r in out.recommendations if r.horizon == "quarter")
    assert (month.decision, month.week, month.week_start) == (
        "recommend",
        4,
        date(2026, 3, 8),
    )
    assert (quarter.decision, quarter.week, quarter.week_start) == (
        "recommend",
        10,
        date(2026, 4, 19),
    )
    assert quarter.drivers == ["event E007 on 2026-04-21"]
    assert out.recommended == 2


def test_weeks_outside_next_month_and_quarter_are_ignored() -> None:
    out = _run({1: 3.0, 2: 3.0, 21: 3.0}, {1: TITLES, 2: TITLES, 21: TITLES})
    assert out.recommendations == []
    assert out.week_status == []


def test_unclear_titles_are_never_recommended() -> None:
    out = _run({4: 2.0}, {4: TITLES})
    for r in out.recommendations:
        assert "T0099" not in [t.title_id for t in r.titles]


def test_money_uses_the_launch_week_formulas_with_forecast_uplift() -> None:
    out = _run({4: 2.0}, {4: TITLES})
    month = next(r for r in out.recommendations if r.horizon == "month")
    per_title = 1000.0 / 4.3 * 2.0 * 12 * 0.5 * 200 / 1000
    assert abs(month.revenue - 15 * per_title) < 0.1
    prep = 8 * 20 * 100 / 60 + 7 * 10 * 100 / 60  # 8 cold, 7 warm
    assert abs(month.cost - (prep + 7 * 100)) < 0.1
    assert month.titles[0].storage_tier == "warm"  # equal revenue: warm first


def test_too_few_cleared_hours_is_a_skip_with_the_reason() -> None:
    out = _run({5: 2.0}, {5: TITLES[:5]})
    month = next(r for r in out.recommendations if r.horizon == "month")
    assert month.decision == "skip"
    assert "h of cleared slots" in month.reason
    assert month.titles == []


def test_rights_are_checked_for_the_exact_week() -> None:
    # trending in weeks 4 and 5, but titles are only cleared in week 5
    out = _run({4: 2.0, 5: 2.0}, {5: TITLES})
    month = next(r for r in out.recommendations if r.horizon == "month")
    assert month.week == 5


def test_no_trending_week_means_no_recommendation() -> None:
    out = _run({}, {4: TITLES})
    assert out.recommendations == []


def test_week_status_shows_every_week_of_month_and_quarter() -> None:
    out = _run({4: 2.0, 5: 2.0}, {5: TITLES})
    by_week = {w.week: w for w in out.week_status}
    assert sorted(by_week) == list(range(3, 21))
    assert by_week[3].status == "not_trending"
    assert by_week[4].status == "blocked" and by_week[4].cleared_titles == 0
    assert by_week[5].status == "available" and by_week[5].cleared_titles == 15
