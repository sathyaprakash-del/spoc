from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from contract.block import make_context
from contract.store import Store

from .block import ForecastTrends, ForecastTrendsInput, forecast_series

AS_OF = date(2026, 2, 1)  # a Sunday; latest trend week starts 2026-01-26
LATEST = date(2026, 1, 26)


def _trend_rows(topic: str, terr: str, values: list[float]) -> list[dict[str, Any]]:
    start = LATEST - timedelta(weeks=len(values) - 1)
    return [
        {
            "topic": topic,
            "territory": terr,
            "week": (start + timedelta(weeks=i)).isoformat(),
            "search_interest": v,
        }
        for i, v in enumerate(values)
    ]


def _store(
    trends: list[dict[str, Any]], events: list[dict[str, Any]] | None = None
) -> Store:
    store = Store()
    store.load_rows("raw.trends_weekly", trends)
    store.load_rows(
        "raw.topics",
        [
            {
                "topic": "80s comedy",
                "genre": "comedy",
                "year_from": 1980,
                "year_to": 1989,
            },
            {
                "topic": "90s comedy",
                "genre": "comedy",
                "year_from": 1990,
                "year_to": 1999,
            },
            {
                "topic": "90s horror",
                "genre": "horror",
                "year_from": 1990,
                "year_to": 1999,
            },
        ],
    )
    store.load_rows(
        "raw.events",
        events
        or [
            {
                "event_id": "E000",
                "date": "2020-01-01",
                "territory": "IT",
                "kind": "award",
                "description": "x",
                "related_topic": "none",
            }
        ],
    )
    return store


def _run(store: Store, **settings: Any) -> Any:
    # these tests use the first 13 weeks from the launch week, so week 1 is 8-14 Feb
    settings = {
        "horizon_weeks": 13,
        "first_offset_days": 7,
        "method": "fade",
        **settings,
    }
    ctx = make_context(store=store, settings=settings)
    return ForecastTrends().run(ForecastTrendsInput(as_of_date=AS_OF), ctx).output


def test_flat_series_gives_flat_forecast() -> None:
    out = _run(_store(_trend_rows("80s comedy", "IT", [40.0] * 52)))
    assert len(out.forecasts) == 13
    assert all(abs(f.predicted_uplift - 1.0) < 1e-6 for f in out.forecasts)
    assert out.forecasts[0].week_start == date(2026, 2, 8)


def test_fade_spike_cools_towards_normal() -> None:
    values = [30.0] * 49 + [33.0, 45.0, 60.0]
    out = _run(_store(_trend_rows("80s comedy", "IT", values)))
    uplifts = [f.predicted_uplift for f in out.forecasts]
    assert uplifts[0] > 1.3
    assert uplifts == sorted(uplifts, reverse=True)
    assert uplifts[-1] < 1.1


def test_damped_trend_flattens() -> None:
    out = forecast_series([10.0, 20.0, 30.0, 40.0], 6, "damped", phi=0.5)
    steps = [b - a for a, b in zip(out, out[1:], strict=False)]
    assert all(x > 0 for x in steps)
    assert steps == sorted(steps, reverse=True)


def test_naive_and_moving_average() -> None:
    assert forecast_series([1, 2, 3], 2, "naive") == [3.0, 3.0]
    assert forecast_series([2, 4, 6], 1, "moving_avg", window_weeks=2) == [5.0]


def test_weeks_after_as_of_are_never_read() -> None:
    rows = _trend_rows("80s comedy", "IT", [40.0] * 52)
    rows.append(
        {
            "topic": "80s comedy",
            "territory": "IT",
            "week": "2026-02-02",
            "search_interest": 100,
        }
    )
    out = _run(_store(rows))
    assert all(abs(f.predicted_uplift - 1.0) < 1e-6 for f in out.forecasts)


def test_upcoming_event_lifts_its_week_by_the_measured_past_lift() -> None:
    values = [40.0] * 52
    events = []
    for i, weeks_back in enumerate([10, 20, 30]):
        wk = LATEST - timedelta(weeks=weeks_back)
        values[51 - weeks_back] = 80.0  # past event week doubles interest
        events.append(
            {
                "event_id": f"E{i:03d}",
                "date": (wk + timedelta(days=2)).isoformat(),
                "territory": "IT",
                "kind": "award",
                "description": "x",
                "related_topic": "80s comedy",
            }
        )
    events.append(
        {
            "event_id": "E099",
            "date": "2026-02-24",  # inside week 3 (2026-02-22 .. 2026-02-28)
            "territory": "IT",
            "kind": "release",
            "description": "x",
            "related_topic": "80s comedy",
        }
    )
    out = _run(
        _store(_trend_rows("80s comedy", "IT", values), events), method="moving_avg"
    )
    assert out.past_events_used == 3
    assert out.event_lift > 1.5
    week3 = next(f for f in out.forecasts if f.week == 3)
    week2 = next(f for f in out.forecasts if f.week == 2)
    assert week3.predicted_interest > week2.predicted_interest
    assert any("E099" in d for d in week3.drivers)


def test_calendar_day_lifts_matching_genre_and_territory_in_any_year() -> None:
    trends = _trend_rows("80s comedy", "IT", [40.0] * 52) + _trend_rows(
        "90s horror", "IT", [40.0] * 52
    )
    cal = [{"name": "Lantern Night", "month_day": "02-25", "territories": ["IT"],
            "genres": ["horror"], "lift": 1.6}]  # fmt: skip
    out = _run(_store(trends), method="moving_avg", calendar=cal)
    horror3 = next(f for f in out.forecasts if f.topic == "90s horror" and f.week == 3)
    comedy3 = next(f for f in out.forecasts if f.topic == "80s comedy" and f.week == 3)
    assert abs(horror3.predicted_uplift - 1.6) < 1e-6
    assert abs(comedy3.predicted_uplift - 1.0) < 1e-6
    assert horror3.drivers == ["calendar Lantern Night (02-25)"]


def test_empty_calendar_and_no_events_change_nothing() -> None:
    out = _run(_store(_trend_rows("80s comedy", "IT", [40.0] * 52)), calendar=[])
    assert out.event_lift == 1.0
    assert all(f.drivers == [] for f in out.forecasts)


def test_default_horizon_is_26_weeks_after_the_launch_week() -> None:
    store = _store(_trend_rows("80s comedy", "IT", [40.0] * 52))
    ctx = make_context(store=store)
    out = ForecastTrends().run(ForecastTrendsInput(as_of_date=AS_OF), ctx).output
    assert len(out.forecasts) == 26
    assert out.forecasts[0].week_start == date(2026, 2, 15)
    assert out.forecasts[-1].week_start == date(2026, 8, 9)


def test_season_index_learns_a_yearly_bump() -> None:
    from .block import season_index

    values = [40.0] * 156
    for year_start in (0, 52):
        values[year_start + 30] = 80.0  # same week in years 1 and 2
    assert abs(season_index(values, 134) - 2.0) < 0.1  # week 30 of year 3
    assert abs(season_index(values, 135) - 1.0) < 0.1
    assert season_index(values[:60], 82) == 1.0  # one past year is not enough


def test_auto_uses_seasonal_fade_with_three_years_and_fade_with_one() -> None:
    from .block import resolve_method

    assert resolve_method("auto", 156) == "seasonal_fade"
    assert resolve_method("auto", 52) == "fade"
    assert resolve_method("moving_avg", 156) == "moving_avg"


def test_seasonal_fade_forecasts_a_learned_festival_week_and_skips_the_calendar() -> (
    None
):
    values = [40.0] * 156
    # a bump 4 weeks after the latest week, in each of the three earlier years
    for back in (52, 104, 156):
        values[155 + 4 - back] = 80.0
    # a similar theme (same genre, same territory) shares the season
    rows = _trend_rows("80s comedy", "IT", values) + _trend_rows(
        "90s comedy", "IT", values
    )
    cal = [
        {
            "name": "Lantern Night",
            "month_day": "03-01",
            "territories": [],
            "genres": [],
            "lift": 3.0,
        }
    ]
    ctx = make_context(
        store=_store(rows),
        settings={
            "method": "auto",
            "horizon_weeks": 13,
            "first_offset_days": 7,
            "calendar": cal,
        },
    )
    out = ForecastTrends().run(ForecastTrendsInput(as_of_date=AS_OF), ctx).output
    assert out.method == "seasonal_fade"
    by_h = {f.week: f for f in out.forecasts}
    # outlook week k sits k+1 weeks after the latest trend week, so step 4 is week 3
    assert by_h[3].predicted_uplift > 1.8
    assert any(d.startswith("learned season") for d in by_h[3].drivers)
    assert all(not d.startswith("calendar") for f in out.forecasts for d in f.drivers)


def _hump(values: list[float], centre: int, peak: float, side: float) -> None:
    values[centre] = peak
    values[centre - 1] = side
    values[centre + 1] = side


def test_season_must_repeat_every_year_at_a_similar_size() -> None:
    from .block import season_index

    steady = [40.0] * 156
    for y in (0, 52, 104):
        _hump(steady, y + 30, 76.0, 52.0)  # about x1.9 every year
    assert season_index(steady, 134) > 1.7

    luck = [40.0] * 156
    _hump(luck, 82, 100.0, 60.0)  # x2.5 one year ...
    _hump(luck, 30, 40.0, 40.0)  # ... and nothing the year before
    assert season_index(luck, 134) == 1.0

    uneven = [40.0] * 156
    _hump(uneven, 82, 100.0, 60.0)  # x2.5 ...
    _hump(uneven, 30, 50.0, 46.0)  # ... then x1.25: too different to trust
    assert season_index(uneven, 134) == 1.0


def test_a_single_week_blip_is_not_a_season_but_a_hump_is() -> None:
    from .block import season_index

    blip = [40.0] * 156
    for y in (30, 82):
        blip[y] = 54.0  # x1.35 for one week only: the 3-week hump is about x1.1
    assert season_index(blip, 134) == 1.0

    hump = [40.0] * 156
    for y in (30, 82):
        _hump(hump, y, 54.0, 50.0)
    assert season_index(hump, 134) > 1.15


def test_a_season_seen_in_one_theme_alone_is_halved() -> None:
    from .block import share_seasons

    genres = {
        "80s comedy": {"comedy"},
        "90s comedy": {"comedy"},
        "90s horror": {"horror"},
    }
    shared = share_seasons(
        {("80s comedy", "IT"): [1.8, 1.0], ("90s comedy", "IT"): [1.6, 1.0]}, genres
    )
    assert shared[("80s comedy", "IT")] == [1.8, 1.0]
    alone = share_seasons(
        {("80s comedy", "IT"): [1.8], ("90s horror", "IT"): [1.6]}, genres
    )
    assert alone[("80s comedy", "IT")] == [1.4]


def _moment(name: str, **kw: Any) -> dict[str, Any]:
    # outlook week 3 in these tests starts 2026-02-22
    return {
        "territory": "IT",
        "week_start": "2026-02-22",
        "name": name,
        "reason": "why",
        **kw,
    }


def _with_moments(
    values: list[float], moments: list[dict[str, Any]], method: str = "fade"
) -> Any:
    from .block import MomentIn

    rows = _trend_rows("80s comedy", "IT", values)
    ctx = make_context(
        store=_store(rows),
        settings={"method": method, "horizon_weeks": 13, "first_offset_days": 7},
    )
    inp = ForecastTrendsInput(
        as_of_date=AS_OF, moments=[MomentIn.model_validate(m) for m in moments]
    )
    out = ForecastTrends().run(inp, ctx).output
    return {f.week: f for f in out.forecasts if f.topic == "80s comedy"}


def test_an_ai_only_moment_gets_a_small_capped_boost() -> None:
    flat = [40.0] * 52
    by = _with_moments(
        flat, [_moment("Laugh Day", boost_genres=["comedy"], source="model", lift=3.0)]
    )
    assert abs(by[3].predicted_uplift - 1.2) < 0.01
    assert any("(AI only)" in d for d in by[3].drivers)
    assert abs(by[4].predicted_uplift - 1.0) < 0.01


def test_a_calendar_moment_uses_its_lift_and_busy_weeks_go_down() -> None:
    flat = [40.0] * 52
    by = _with_moments(
        flat, [_moment("Fest", boost_genres=["comedy"], source="calendar", lift=1.5)]
    )
    assert abs(by[3].predicted_uplift - 1.5) < 0.01
    busy = _with_moments(flat, [_moment("Final", busy_elsewhere=True, source="model")])
    assert abs(busy[3].predicted_uplift - 0.9) < 0.01


def test_an_avoid_moment_is_marked_for_the_outlook() -> None:
    by = _with_moments([40.0] * 52, [_moment("Memorial", avoid_genres=["comedy"])])
    assert any(d.startswith("avoid: Memorial") for d in by[3].drivers)


def test_a_moment_matching_a_learned_season_confirms_it_without_extra_boost() -> None:
    values = [40.0] * 156
    for back in (52, 104, 156):
        values[155 + 4 - back] = 80.0
    peers = _trend_rows("90s comedy", "IT", values)
    from .block import MomentIn

    rows = _trend_rows("80s comedy", "IT", values) + peers
    ctx = make_context(
        store=_store(rows),
        settings={"method": "auto", "horizon_weeks": 13, "first_offset_days": 7},
    )
    m = MomentIn.model_validate(
        _moment("Laugh Day", boost_genres=["comedy"], source="model")
    )
    out = (
        ForecastTrends()
        .run(ForecastTrendsInput(as_of_date=AS_OF, moments=[m]), ctx)
        .output
    )
    f = next(f for f in out.forecasts if f.topic == "80s comedy" and f.week == 3)
    assert any(d.startswith("confirmed by Laugh Day") for d in f.drivers)
    assert not any("(AI only)" in d for d in f.drivers)
