"""Collect the last N weeks of India trend signals and store them in SQLite.

    make scout                      # data/out/live/spoc.duckdb, 23 weeks, cached responses reused
    uv run python -m scout.run --db data/out/live/spoc.duckdb --weeks 23 --refresh

For each topic: fetch daily page views of its Wikipedia articles, sum them per week, scale each
topic's series to 0-100 (its busiest week = 100, like search-interest indexes) and write the rows
to `trends_live`. A topic with an article that is missing, or with no views at all, is reported
and not stored: the scout never fills a gap with a guess.
"""

from __future__ import annotations

import argparse
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb

from scout.db import ensure_tables
from scout.topics import TERRITORY, TOPICS, TrendTopic
from scout.wikipedia import (
    Fetch,
    article_url,
    daily_views,
    http_get,
    resolve_title,
    week_window,
    weekly_views,
)

SCOPE = "wikipedia page views, en+hi editions (a proxy for India, not a country count)"


@dataclass
class TopicResult:
    topic: str
    ok: bool
    reason: str = ""
    views: list[int] = field(default_factory=list)
    interest: list[int] = field(default_factory=list)
    sources: list[tuple[str, str, str, str, int]] = field(default_factory=list)


def scale(views: list[int]) -> list[int]:
    """0-100 relative to the topic's busiest week."""
    top = max(views)
    return [round(100 * v / top) for v in views]


def collect_topic(
    topic: TrendTopic,
    weeks: list[date],
    *,
    cache_dir: Path,
    fetch: Fetch,
    refresh: bool,
) -> TopicResult:
    start, end = weeks[0], weeks[-1] + timedelta(days=6)
    totals = [0] * len(weeks)
    sources: list[tuple[str, str, str, str, int]] = []
    missing: list[str] = []
    for project, asked in topic.articles:
        article = resolve_title(
            project, asked, cache_dir=cache_dir, fetch=fetch, refresh=refresh
        )
        if article is None:
            sources.append((project, asked, "", "missing_article", 0))
            missing.append(f"{project}:{asked}")
            continue
        daily = daily_views(
            project,
            article,
            start,
            end,
            cache_dir=cache_dir,
            fetch=fetch,
            refresh=refresh,
        )
        url = article_url(project, article, start, end)
        if daily is None:
            sources.append((project, article, url, "no_data", 0))
            missing.append(f"{project}:{article}")
            continue
        sources.append((project, article, url, "ok", len(daily)))
        totals = [
            a + b for a, b in zip(totals, weekly_views(daily, weeks), strict=True)
        ]
    if missing:
        return TopicResult(
            topic.topic, False, "no data for " + ", ".join(missing), sources=sources
        )
    if max(totals) == 0:
        return TopicResult(
            topic.topic, False, "no views in the window", sources=sources
        )
    return TopicResult(
        topic.topic, True, views=totals, interest=scale(totals), sources=sources
    )


def store(
    con: duckdb.DuckDBPyConnection,
    results: list[TopicResult],
    weeks: list[date],
    *,
    today: date,
    started: datetime,
) -> str:
    ensure_tables(con)
    run_id = started.strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    fetched = started.isoformat(timespec="seconds")
    con.execute("BEGIN TRANSACTION")
    try:
        for r in results:
            con.execute("DELETE FROM trend_sources WHERE topic = ?", (r.topic,))
            con.executemany(
                "INSERT INTO trend_sources VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(r.topic, p, a, u, s, d, fetched) for p, a, u, s, d in r.sources],
            )
            if not r.ok:
                continue
            con.execute(
                "DELETE FROM trends_live WHERE topic = ? AND territory = ?",
                (r.topic, TERRITORY),
            )
            con.executemany(
                "INSERT INTO trends_live VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (r.topic, TERRITORY, w.isoformat(), v, i, SCOPE)
                    for w, v, i in zip(weeks, r.views, r.interest, strict=True)
                ],
            )
        failed = "; ".join(f"{r.topic} ({r.reason})" for r in results if not r.ok)
        con.execute(
            "INSERT INTO scout_runs VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, fetched, (today - timedelta(days=1)).isoformat(), len(weeks),
             sum(r.ok for r in results), failed),
        )  # fmt: skip
    except BaseException:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")
    return run_id


def run(
    db: Path,
    *,
    weeks_n: int = 23,
    cache_dir: Path = Path("runs/scout/raw"),
    refresh: bool = False,
    fetch: Fetch = http_get,
    today: date | None = None,
    topics: tuple[TrendTopic, ...] = TOPICS,
) -> list[TopicResult]:
    today = today or date.today()
    weeks = week_window(today, weeks_n)
    started = datetime.now()
    results = [
        collect_topic(t, weeks, cache_dir=cache_dir, fetch=fetch, refresh=refresh)
        for t in topics
    ]
    db.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db))
    try:
        run_id = store(con, results, weeks, today=today, started=started)
    finally:
        con.close()
    print(f"scout run {run_id}: weeks {weeks[0]} .. {weeks[-1]} -> {db}")
    return results


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, default=Path("data/out/live/spoc.duckdb"))
    ap.add_argument("--weeks", type=int, default=23)
    ap.add_argument("--cache", type=Path, default=Path("runs/scout/raw"))
    ap.add_argument("--refresh", action="store_true", help="fetch again even if cached")
    args = ap.parse_args()
    results = run(
        args.db, weeks_n=args.weeks, cache_dir=args.cache, refresh=args.refresh
    )
    for r in results:
        if r.ok:
            print(
                f"  ok      {r.topic:26} peak {max(r.views):>9,} views/week, latest {r.interest[-1]:>3}/100"
            )
        else:
            print(f"  FAILED  {r.topic:26} {r.reason}")
    ok = sum(r.ok for r in results)
    print(f"{ok} of {len(results)} topics stored")


if __name__ == "__main__":
    main()
