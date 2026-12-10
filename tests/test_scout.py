"""scout: weekly page views from Wikipedia into DuckDB. No network: a fake fetcher answers."""

import importlib.util
import json
import subprocess
import sys
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import unquote

import duckdb
import pytest

from scout.run import run, scale
from scout.topics import TrendTopic
from scout.wikipedia import week_window, weekly_views

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 9)  # a Wednesday


class Fake:
    def __init__(
        self, fetch: Callable[[str], tuple[int, str]], calls: list[str]
    ) -> None:
        self.fetch = fetch
        self.calls = calls

    def __call__(self, url: str) -> tuple[int, str]:
        return self.fetch(url)


def fake_fetch(
    missing: set[str] | None = None, redirects: dict[str, str] | None = None
) -> Fake:
    missing = missing or set()
    redirects = redirects or {}
    calls: list[str] = []

    def fetch(url: str) -> tuple[int, str]:
        calls.append(url)
        if "w/api.php" in url:
            title = unquote(url.split("titles=")[1])
            if title in missing:
                return 200, json.dumps(
                    {"query": {"pages": {"-1": {"title": title, "missing": ""}}}}
                )
            final = redirects.get(title, title)
            return 200, json.dumps({"query": {"pages": {"1": {"title": final}}}})
        # daily views: 10 on every day, 100 on the Monday of the latest week
        start = date(int(url[-17:-13]), int(url[-13:-11]), int(url[-11:-9]))
        end = date(int(url[-8:-4]), int(url[-4:-2]), int(url[-2:]))
        items = []
        day = start
        while day <= end:
            views = 100 if day == end - timedelta(days=6) else 10
            items.append({"timestamp": f"{day:%Y%m%d}00", "views": views})
            day += timedelta(days=1)
        return 200, json.dumps({"items": items})

    return Fake(fetch, calls)


def test_week_window_uses_complete_weeks_only() -> None:
    weeks = week_window(TODAY, 23)
    assert len(weeks) == 23
    assert all(w.weekday() == 0 for w in weeks)
    assert weeks[-1] == date(2026, 11, 30)  # the week of Dec 7 is still running
    assert weeks[-1] + timedelta(days=6) < TODAY
    # a Monday: yesterday was Sunday, so the week that just ended counts
    assert week_window(date(2026, 12, 7), 1) == [date(2026, 11, 30)]


def test_weekly_views_sums_days_and_counts_missing_days_as_zero() -> None:
    monday = date(2026, 11, 30)
    daily = {monday: 5, monday + timedelta(days=2): 7, monday + timedelta(days=8): 100}
    assert weekly_views(daily, [monday, monday + timedelta(days=7)]) == [12, 100]


def test_scale_makes_the_busiest_week_100() -> None:
    assert scale([10, 40, 20]) == [25, 100, 50]


def test_run_stores_23_weeks_per_topic_and_reports_a_missing_article(
    tmp_path: Path,
) -> None:
    topics = (
        TrendTopic("Good", "drama", (("en.wikipedia", "Good"),)),
        TrendTopic("Gone", "drama", (("en.wikipedia", "Gone"),)),
        TrendTopic("Redirected", "drama", (("en.wikipedia", "Old name"),)),
    )
    fetch = fake_fetch(missing={"Gone"}, redirects={"Old name": "New name"})
    db = tmp_path / "t.duckdb"
    results = run(
        db, cache_dir=tmp_path / "raw", fetch=fetch, today=TODAY, topics=topics
    )
    assert [r.ok for r in results] == [True, False, True]
    assert "no data for en.wikipedia:Gone" in results[1].reason
    con = duckdb.connect(str(db), read_only=True)
    (n,) = con.execute(
        "SELECT COUNT(*) FROM trends_live WHERE topic = 'Good'"
    ).fetchall()[0]
    assert n == 23
    assert con.execute(
        "SELECT COUNT(*) FROM trends_live WHERE topic = 'Gone'"
    ).fetchall()[0] == (0,)
    (peak,) = con.execute(
        "SELECT MAX(search_interest) FROM trends_live WHERE topic = 'Good'"
    ).fetchall()[0]
    assert peak == 100  # the busiest week
    assert con.execute(
        "SELECT status FROM trend_sources WHERE topic = 'Gone'"
    ).fetchall()[0] == ("missing_article",)
    assert con.execute(
        "SELECT article FROM trend_sources WHERE topic = 'Redirected'"
    ).fetchall()[0] == ("New name",)
    assert con.execute("SELECT topics_ok FROM scout_runs").fetchall()[0] == (2,)


def test_a_second_run_uses_the_cache_and_replaces_rows(tmp_path: Path) -> None:
    topics = (TrendTopic("Good", "drama", (("en.wikipedia", "Good"),)),)
    fetch = fake_fetch()
    db = tmp_path / "t.duckdb"
    run(db, cache_dir=tmp_path / "raw", fetch=fetch, today=TODAY, topics=topics)
    first_calls = len(fetch.calls)
    run(db, cache_dir=tmp_path / "raw", fetch=fetch, today=TODAY, topics=topics)
    assert len(fetch.calls) == first_calls
    con = duckdb.connect(str(db), read_only=True)
    assert con.execute("SELECT COUNT(*) FROM trends_live").fetchall()[0] == (23,)
    assert con.execute("SELECT COUNT(*) FROM scout_runs").fetchall()[0] == (2,)


def test_make_db_keeps_the_scouts_tables(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "build_db", ROOT / "data" / "build_db.py"
    )
    assert spec is not None and spec.loader is not None
    build_db = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_db)
    data = tmp_path / "out"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "data" / "generate.py"),
            "--seed",
            "7",
            "--out",
            str(data),
        ],
        check=True,
        capture_output=True,
    )
    db = tmp_path / "t.duckdb"
    build_db.build(data, db, 23)
    topics = (TrendTopic("Good", "drama", (("en.wikipedia", "Good"),)),)
    run(db, cache_dir=tmp_path / "raw", fetch=fake_fetch(), today=TODAY, topics=topics)
    build_db.build(data, db, 23)  # rebuild from the CSVs
    con = duckdb.connect(str(db), read_only=True)
    assert con.execute("SELECT COUNT(*) FROM trends_live").fetchall()[0] == (23,)
    assert con.execute("SELECT COUNT(*) FROM titles").fetchall()[0][0] > 1000


@pytest.mark.parametrize("n", [1, 5])
def test_week_window_length(n: int) -> None:
    assert len(week_window(TODAY, n)) == n


def test_feed_reader_copes_with_cdata_namespaces_and_a_cut_feed() -> None:
    from scout.feeds import parse_feed

    text = (
        '<rss xmlns:media="m"><channel><item><title><![CDATA[Big & <b>bold</b> film]]></title>'
        "<link>https://a.com/1</link><pubDate>Mon</pubDate><media:content url='x'/>"
        "<description>&lt;p&gt;Hi&lt;/p&gt; there</description></item><item><title>Cut"
    )
    items = parse_feed(text)
    assert [(i.title, i.link, i.summary) for i in items] == [
        ("Big & bold film", "https://a.com/1", "Hi there")
    ]
    atom = '<feed><entry><title>T</title><link href="https://b.com/2"/></entry></feed>'
    assert parse_feed(atom)[0].link == "https://b.com/2"
    assert (
        parse_feed("<item><title>x</title><link>javascript:alert(1)</link></item>")[
            0
        ].link
        == ""
    )


def test_trends_window_and_scoring() -> None:
    from datetime import date

    from scout.logic import Riser, parse_top, score, window
    from scout.signals import attribute_state

    recent, baseline = window(date(2026, 12, 8), 10)
    assert recent[0] == date(2026, 11, 29) and recent[-1] == date(2026, 12, 8)
    assert baseline[-1] == date(2026, 11, 28) and len(baseline) == 10

    top = json.dumps(
        {"items": [{"articles": [
            {"article": "Main_Page", "views": 9},
            {"article": "Special:Search", "views": 8},
            {"article": "Tiger", "views": 7},
        ]}]}
    )  # fmt: skip
    assert parse_top(top) == {"Tiger": 7}

    def riser(
        recent: int,
        baseline: int,
        days_above: int,
        news: int = 0,
        regions: dict[str, int] | None = None,
    ) -> Riser:
        r = Riser(
            "ta", "X", {}, recent=recent, baseline=baseline, days_above=days_above
        )
        r.news_total = news
        r.gt_regions = regions or {}
        return r

    steady = score(riser(1000, 1000, 5))
    risen = score(riser(4000, 1000, 8))
    new = score(riser(15000, 0, 10))
    assert steady.trend == 0.0 < risen.trend < new.trend  # continuous, so no ties
    assert "social_engagement" in new.signals["not_available"]
    assert new.regional == 0.0  # no state evidence yet
    assert 0 < new.confidence <= 1

    # with state data and news the score uses those signals and rescales the weights
    rich = riser(4000, 1000, 8, news=40, regions={"IN-TN": 90})
    rich.geo = attribute_state("ta", rich.gt_regions, [])
    got = score(rich)
    assert got.regional > 70 and set(got.signals) >= {
        "pageview_growth",
        "search_interest",
        "news_frequency",
        "regional_relevance",
    }
    assert (
        abs(
            sum(v["weight"] for k, v in got.signals.items() if k != "not_available") - 1
        )
        < 0.01
    )


def test_google_lookups_go_to_film_relevant_topics_first_and_cached_ones_are_free() -> (
    None
):
    from scout.logic import Labelled, Riser, pick_targets

    def riser(name: str) -> Riser:
        r = Riser("ta", name, {})
        r.names["en"] = name
        return r

    risers = [riser(n) for n in ("A", "B", "C", "D", "E")]
    first = {
        "A": Labelled(key="A", film_relevance="low"),
        "B": Labelled(key="B", film_relevance="medium"),
        "C": Labelled(key="C", film_relevance="high"),
        "D": Labelled(key="D", film_relevance="high"),
        "E": Labelled(key="E", film_relevance="medium"),
    }
    cached_names = {"E"}

    def cached(tool: str, args: dict[str, object]) -> bool:
        return args["keywords"] == ["E"] and tool == "interest_by_region"

    picked = [r.canonical for r in pick_targets(risers, first, 2, cached)]
    assert picked == [
        "C",
        "D",
        "E",
    ]  # A is low relevance; B waits for the next run; E is cached so it is free
    assert "A" not in picked and cached_names == {"E"}
    # with no model there is no judgement: the first ones by gain, up to the limit
    assert [r.canonical for r in pick_targets(risers, {}, 2, None)] == ["A", "B"]


def test_snapshot_history_accumulates_across_runs(tmp_path: Path) -> None:
    from scout.trends import merge_snapshots

    path = tmp_path / "trend_snapshots.csv"
    row = {
        "snapshot_id": "N1",
        "snapshot_date": "2026-12-08",
        "list_region": "IN",
        "rank": 1,
    }
    path.write_text(
        "snapshot_id,snapshot_date,list_region,rank\nN1,2026-12-08,IN,1\n",
        encoding="utf-8",
    )
    merged = merge_snapshots(
        path, [{**row, "snapshot_id": "N2", "snapshot_date": "2026-12-09"}, row]
    )
    assert [r["snapshot_id"] for r in merged] == [
        "N1",
        "N2",
    ]  # older first, no duplicate of N1
