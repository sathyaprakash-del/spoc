"""scout.search_score and scout.apify_run: one search score from every real signal."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from scout.apify_run import run_actor
from scout.mcp import McpConfig, _log_call
from scout.search_score import (
    apify_week_interest,
    parse_traffic,
    score_rows,
    trending_hit,
    youtube_views,
)


def test_traffic_text_becomes_a_number() -> None:
    assert (
        parse_traffic("20K+"),
        parse_traffic("2M+"),
        parse_traffic("500+"),
        parse_traffic(""),
    ) == (20_000, 2_000_000, 500, 0)


def _row(
    name: str,
    google: float,
    youtube: Any,
    trending: float = 0,
    wiki: float = 0,
    news: float = 0,
) -> dict[str, Any]:
    return {
        "name": name, "google": google, "google_name": "English name", "youtube_views": youtube, "trending_traffic": trending,
        "trending_rank": "IN-TN #2", "wikipedia_views": wiki, "news_mentions": news,
    }  # fmt: skip


def test_a_topic_with_views_but_no_google_number_still_scores_and_the_basis_names_what_was_used() -> (
    None
):
    rows = score_rows(
        [
            _row("Hot film", 40, 5_000_000, 20_000, 4_000, 8),
            _row("Quiet", 0, 0, 0, 900, 2),
        ]
    )
    hot, quiet = rows
    assert hot["name"] == "Hot film" and hot["search_score"] > quiet["search_score"] > 0
    assert (
        hot["signals"] == 5
        and "YouTube 5,000,000 views" in hot["basis"]
        and "Google 40" in hot["basis"]
    )
    assert quiet["signals"] == 2 and "Google" not in quiet["basis"]


def test_a_topic_youtube_was_not_asked_about_is_not_marked_down_for_it() -> None:
    asked_zero = _row("A", 10, 0, wiki=100, news=3)
    not_asked = _row("B", 10, "", wiki=100, news=3)
    got = {
        r["name"]: r["search_score"]
        for r in score_rows(
            [asked_zero, not_asked, _row("C", 20, 1_000_000, wiki=500, news=9)]
        )
    }
    assert got["B"] > got["A"]  # B's score is over four signals, A's over five with a 0


def test_only_videos_of_the_last_two_months_count() -> None:
    rows = [
        {"input": "q", "viewCount": 100, "date": "2026-12-01T00:00:00.000Z"},
        {"input": "q", "viewCount": 900, "date": "2025-01-01T00:00:00.000Z"},
    ]
    assert youtube_views(rows, datetime(2026, 12, 10)) == {"q": 100}


def test_the_regions_trending_list_is_preferred() -> None:
    snaps = [
        {"snapshot_date": "2026-12-10", "list_region": "IN", "rank": "1", "query": "makkal kaavalan", "news_title": "", "approx_traffic": "50K+"},
        {"snapshot_date": "2026-12-10", "list_region": "IN-TN", "rank": "4", "query": "makkal kaavalan", "news_title": "", "approx_traffic": "20K+"},
    ]  # fmt: skip
    assert trending_hit(snaps, ["Makkal Kaavalan"], "IN-TN") == ("IN-TN #4", 20_000)


def test_apify_google_trends_is_read_next_to_the_hottest_topic() -> None:
    points = [{"value": [i % 4, 50]} for i in range(14)] + [{"value": [10, 100]}]
    assert apify_week_interest([{"interestOverTime_timelineData": points}]) is not None


def test_an_apify_actor_run_is_started_waited_for_and_read() -> None:
    seen: list[str] = []
    states = iter(["RUNNING", "SUCCEEDED"])

    def call(server: str, tool: str, args: dict[str, Any]) -> str:
        seen.append(tool)
        if tool == "streamers--youtube-scraper":
            return json.dumps({"runId": "R1", "status": "RUNNING"})
        if tool == "get-actor-run":
            return json.dumps(
                {
                    "runId": "R1",
                    "status": next(states),
                    "storages": {"datasets": {"default": {"id": "D1"}}},
                }
            )
        return json.dumps({"items": [{"title": "t", "viewCount": 5}]})

    rows = run_actor(
        call,
        "streamers--youtube-scraper",
        {"searchQueries": ["x"]},
        dataset={"fields": "title,viewCount"},
    )
    assert rows == [{"title": "t", "viewCount": 5}] and seen == [
        "streamers--youtube-scraper",
        "get-actor-run",
        "get-actor-run",
        "get-dataset-items",
    ]


def test_the_mcp_log_names_the_step_server_and_tool(
    tmp_path: Path, monkeypatch: Any
) -> None:
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("SPOC_MCP_LOG", str(log))
    monkeypatch.setenv("SPOC_MCP_STEP", "trend_search")
    _log_call("apify", "streamers--youtube-scraper", cached=False)
    line = json.loads(log.read_text(encoding="utf-8"))
    assert (line["step"], line["server"], line["tool"], line["cached"]) == (
        "trend_search",
        "apify",
        "streamers--youtube-scraper",
        False,
    )


def test_the_apify_server_lists_the_actors_and_never_caches_a_run_status() -> None:
    apify = McpConfig.load().servers["apify"]
    assert {
        "streamers--youtube-scraper",
        "apify--google-trends-scraper",
        "get-actor-run",
        "get-dataset-items",
    } <= set(apify.allow_tools)
    assert "get-actor-run" in apify.no_cache_tools
