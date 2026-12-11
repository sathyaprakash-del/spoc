"""scout.interest: Google Trends interest on one scale for all topics, and the top lists built from it."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scout.build_out import build, top_search_hit
from scout.interest import Item, collect, parse_summary
from tests.helpers import make_input, rows, topic, write


def _answer(levels: dict[str, float]) -> str:
    """A Trendzeist answer in which each keyword holds a flat level, over the last 8 days."""
    points = [
        {"date": f"2026-12-{d:02d}", "values": dict(levels)} for d in range(3, 11)
    ]
    summary = {
        k: {
            "available": True,
            "mean": v,
            "latest": v,
            "peak": v,
            "peak_date": "2026-12-10",
            "direction": "steady",
        }
        for k, v in levels.items()
    }
    return json.dumps({"points": points, "summary": summary})


def test_the_week_is_the_mean_of_the_last_seven_days_of_the_curve() -> None:
    points = [
        {"date": f"2026-12-{d:02d}", "values": {"a": 10.0 if d < 5 else 50.0}}
        for d in range(1, 11)
    ]
    got = parse_summary(
        json.dumps(
            {
                "points": points,
                "summary": {
                    "a": {"available": True, "mean": 1, "latest": 50, "peak": 50}
                },
            }
        )
    )
    assert (
        got["a"]["week"] == (10 * 1 + 50 * 6) / 7
    )  # 4-10 December: one day at 10, six at 50


def test_topics_asked_in_different_batches_end_up_on_one_scale() -> None:
    # Google scales every query to its own peak: the anchor is 50 in the first query and 25 in the second, so the
    # second batch's numbers must be doubled before they are compared with the first batch's
    levels = {"A": 50.0, "B": 20.0, "C": 10.0, "D": 5.0, "E": 5.0, "F": 40.0, "G": 8.0}
    scale = {"first": 1.0, "second": 0.5}
    seen: list[list[str]] = []

    def call(tool: str, args: dict[str, Any]) -> str:
        keys = args["keywords"]
        seen.append(keys)
        k = scale["first" if len(seen) == 1 else "second"]
        return _answer({name: levels[name] * k for name in keys})

    items = [Item(f"T{n}", n, 100 - i) for i, n in enumerate("ABCDEFG")]
    got = {r["query"]: r for r in collect(call, items, log=lambda _t: None)}
    assert len(seen) == 2 and seen[1][0] == "A" and len(seen[0]) == 5
    assert (
        got["F"]["interest_latest"] == got["A"]["interest_latest"] * 40 / 50
    )  # 40 against the anchor's 50
    assert got["A"]["interest_latest"] == 100.0 and all(
        r["comparable"] == "yes" for r in got.values()
    )


def test_a_batch_google_refused_leaves_its_topics_without_a_number() -> None:
    calls = [0]

    def call(tool: str, args: dict[str, Any]) -> str | None:
        calls[0] += 1
        return _answer({k: 10.0 for k in args["keywords"]}) if calls[0] == 1 else None

    items = [Item(f"T{n}", n, 100 - i) for i, n in enumerate("ABCDEFG")]
    got = {r["query"] for r in collect(call, items, log=lambda _t: None)}
    assert got == {"A", "B", "C", "D", "E"}


def test_a_top_search_is_found_by_the_topics_names_in_the_query_or_the_headline() -> (
    None
):
    snapshots = [
        {
            "snapshot_date": "2026-12-10",
            "list_region": "IN",
            "rank": "3",
            "query": "x",
            "approx_traffic": "500+",
            "news_title": "Makkal Kaavalan release date",
        },
        {
            "snapshot_date": "2026-12-10",
            "list_region": "IN-TN",
            "rank": "1",
            "query": "makkal kaavalan",
            "approx_traffic": "1000+",
            "news_title": "",
        },
        {
            "snapshot_date": "2026-12-09",
            "list_region": "IN",
            "rank": "1",
            "query": "makkal kaavalan",
            "approx_traffic": "9000+",
            "news_title": "",
        },
    ]
    assert top_search_hit(snapshots, ["Makkal Kaavalan"]) == ("IN-TN #1", "1000+")
    assert top_search_hit(snapshots, ["Nothing Here"]) == ("", "")


def test_the_build_writes_the_top_numbers_in_english_and_ranked(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(
        base,
        tmp_path,
        [topic("T1", "Makkal Kaavalan"), topic("T2", "Aaruguru Pativratalu")],
    )
    # the helper's events carry no score: give them one, and the interest Google answered with
    events: list[dict[str, Any]] = [
        dict(e) for e in rows(src / "live" / "trend_events.csv")
    ]
    for e, score in zip(events, (60, 90), strict=True):
        e["trend_score"], e["growth_percentage"], e["recent_views"] = score, 500, 1000
    write(src / "live" / "trend_events.csv", events)
    write(
        src / "live" / "trend_interest.csv",
        [
            {"topic_id": "T1", "interest_week": 8.0, "direction": "rising"},
            {"topic_id": "T2", "interest_week": 2.0, "direction": "falling"},
        ],
    )
    build(src)
    top = rows(src / "output" / "top_trends.csv")
    assert [(r["rank"], r["topic"]) for r in top] == [
        ("1", "Aaruguru Pativratalu"),
        ("2", "Makkal Kaavalan"),
    ]  # by trend score
    assert (
        top[0]["interest"] == "25.0" and top[1]["interest"] == "100.0"
    )  # an index: the most searched is 100
    assert (
        top[0]["interest_source"] == "google_trends"
        and top[1]["interest_direction"] == "rising"
    )
