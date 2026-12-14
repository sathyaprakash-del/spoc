"""schedule_tools: the agent's tools over a channel's real files (FC01)."""

from fastlib.break_plan import on_air_minutes  # noqa: E402
from fastlib.schedule_tools import (
    BreakPlan,
    CheckDay,
    FillGap,
    FilmRecord,
    FreshFilms,
    ListTitles,
    SeriesEpisodes,
    load_week,
    make_tools,
)  # noqa: E402

WEEK, TRACK = load_week("FC01")
TOOLS = {t.name: t.fn for t in make_tools(WEEK, TRACK)}


def test_every_tool_is_there_and_described_for_the_agent() -> None:
    tools = make_tools(WEEK, TRACK)
    assert [t.name for t in tools] == [
        "list_titles",
        "series_episodes",
        "film_record",
        "fresh_films",
        "break_plan",
        "fill_gap",
        "check_day",
    ]
    assert all(
        t.description and "properties" in t.describe() or t.describe() for t in tools
    )


def test_titles_are_listed_only_for_planned_themes() -> None:
    theme = sorted(WEEK.planned)[0]
    films = TOOLS["list_titles"](ListTitles(theme=theme, kind="film"))
    assert isinstance(films, list)
    assert films and all(f["kind"] == "film" and f["theme"] == theme for f in films)
    skipped = TOOLS["list_titles"](ListTitles(theme="censor board"))
    assert isinstance(skipped, dict) and "not a planned theme" in skipped["error"]


def test_a_series_gives_its_episodes_in_order_and_the_next_one() -> None:
    series = next(
        r["series_id"]
        for r in WEEK.pool.values()
        if r["kind"] == "episode" and r["theme"] in WEEK.planned
    )
    out = TOOLS["series_episodes"](SeriesEpisodes(series_id=series))
    assert isinstance(out, dict)
    numbers = [int(e["episode_no"]) for e in out["episodes"]]
    assert (
        numbers == sorted(numbers) and out["next_episode"] == numbers[0]
    )  # nothing played yet: the series opens with its first
    missing = TOOLS["series_episodes"](SeriesEpisodes(series_id="S999"))
    assert isinstance(missing, dict) and "error" in missing


def test_fresh_films_are_those_not_aired_for_enough_days_before_the_date() -> None:
    day = str(WEEK.first_day)
    fresh = TOOLS["fresh_films"](FreshFilms(days=14, on_date=day))
    assert isinstance(fresh, list)
    assert fresh and all(f["theme"] in WEEK.planned for f in fresh)
    last = {r["title_id"]: r["days_since"] for r in TRACK}
    assert all(
        not last[f["title_id"]] or int(last[f["title_id"]]) + 7 >= 14 for f in fresh
    )  # as_of is 7 days before the first day
    never = TOOLS["fresh_films"](
        FreshFilms(days=400, on_date=day)
    )  # only films that never aired wait that long
    assert isinstance(never, list)
    assert never and all(not last[f["title_id"]] for f in never)
    record = TOOLS["film_record"](FilmRecord(title_id=fresh[0]["title_id"]))
    assert isinstance(record, dict) and record["title"] == fresh[0]["title"]
    missing = TOOLS["film_record"](FilmRecord(title_id="T9999"))
    assert isinstance(missing, dict) and "error" in missing


def test_the_break_plan_matches_the_calculator_and_the_gap_tool_returns_episodes_that_fit() -> (
    None
):
    film = next(r for r in WEEK.pool.values() if r["kind"] == "film")
    plan = TOOLS["break_plan"](
        BreakPlan(title_id=film["title_id"], daypart="prime time")
    )
    assert isinstance(plan, dict)
    assert (
        plan["on_air_minutes"] == on_air_minutes(float(film["duration_min"]), 15, 10)
        and plan["break_at_film_minutes"][0] == 15
    )
    missing = TOOLS["break_plan"](BreakPlan(title_id="nope"))
    assert isinstance(missing, dict) and "error" in missing
    gap = TOOLS["fill_gap"](FillGap(minutes=45))
    assert isinstance(gap, list)
    assert gap and all(
        g["needs_minutes"] <= 45
        and g["kind"] == "episode"
        and g["theme"] in WEEK.planned
        for g in gap
    )
    assert TOOLS["fill_gap"](FillGap(minutes=5)) == []


def test_check_day_reports_what_is_wrong_with_a_short_draft() -> None:
    film = next(
        r["title_id"]
        for r in WEEK.pool.values()
        if r["kind"] == "film" and r["theme"] in WEEK.planned
    )
    out = TOOLS["check_day"](CheckDay(day=0, draft=[{"title_id": film}]))
    assert isinstance(out, dict)
    assert (
        not out["ok"]
        and any("before 24:00" in e for e in out["errors"])
        and out["films"][0]["title_id"] == film
    )
    assert any(
        "a film must start in the first 10 minutes of prime time" in e
        for e in out["errors"]
    )  # the first day is a Sunday
    missing = TOOLS["check_day"](CheckDay(day=9, draft=[]))
    assert isinstance(missing, dict) and "error" in missing
