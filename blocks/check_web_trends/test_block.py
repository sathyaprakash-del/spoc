"""check_web_trends: a valid set passes, and every rule has a case that breaks it."""

from __future__ import annotations

import copy
import json
from datetime import date, timedelta
from typing import Any

from contract.block import make_context
from contract.store import Store

from .block import CheckInput, CheckOutput, CheckWebTrends

TODAY = date(2026, 12, 9)
W0 = date(2026, 11, 29)
DOMAINS = ["thehindu.com", "wikimedia.org", "wikipedia.org"]


def good() -> dict[str, list[dict[str, Any]]]:
    daily = [150] * 10
    sources = [
        {"source_id": "S1", "source_type": "wikipedia_pageviews", "source_url": "https://wikimedia.org/api/rest_v1/x", "source_name": "w"},
        {"source_id": "S2", "source_type": "news_feed", "source_url": "https://www.thehindu.com/a.ece", "source_name": "h"},
        {"source_id": "S3", "source_type": "news_google", "source_url": "https://news.google.com/rss/articles/x", "source_name": "g"},
    ]  # fmt: skip
    obs = [
        {"topic_id": "T1", "language_code": "ta", "metric_type": "wikipedia_pageviews", "metric_value": v,
         "period_start": (W0 + timedelta(days=i)).isoformat(), "period_end": (W0 + timedelta(days=i)).isoformat()}
        for i, v in enumerate(daily)
    ] + [
        {"topic_id": "T1", "language_code": "ta", "metric_type": "wikipedia_pageviews", "metric_value": 200,
         "period_start": "2026-11-19", "period_end": "2026-11-28"},
    ]  # fmt: skip
    event = {
        "event_id": "E1", "topic_id": "T1", "region_code": "IN-TN", "language_code": "ta", "trend_status": "rising",
        "trend_score": 70.0, "recent_views": 1500, "previous_views": 200, "growth_percentage": 650.0,
        "confidence_score": 0.8, "regional_relevance_score": 76.0, "geo_confidence": 0.76,
        "geo_signals": json.dumps({"google_trends": {"IN-TN": 90}, "state_news": [], "confidence_by_state": {"IN-TN": 0.76}}),
        "event_start": "2026-11-29", "trend_reason": "Teaser released.",
        "window_start": "2026-11-29", "window_end": "2026-12-08", "telecast_start": "2026-12-09", "telecast_end": "2026-12-18",
        "evidence_source_ids": json.dumps(["S1", "S2"]),
    }  # fmt: skip
    topics = [
        {"topic_id": "T1", "canonical_name": "Rising Film", "film_relevance": "high"}
    ]
    return {
        "topics": topics,
        "sources": sources,
        "observations": obs,
        "events": [event],
    }


def check(tables: dict[str, list[dict[str, Any]]]) -> CheckOutput:
    ctx = make_context(store=Store(), settings={"allowed_domains": DOMAINS})
    return CheckWebTrends().run(CheckInput(as_of_date=TODAY, **tables), ctx).output


def why(out: CheckOutput) -> str:
    return " | ".join(r for x in out.rejected for r in x.reasons)


def mutated(**event_changes: Any) -> dict[str, list[dict[str, Any]]]:
    t = copy.deepcopy(good())
    t["events"][0].update(event_changes)
    return t


def test_a_valid_set_passes_and_keeps_only_what_it_cites() -> None:
    t = good()
    t["sources"].append(
        {
            "source_id": "S9",
            "source_type": "news_feed",
            "source_url": "https://www.thehindu.com/z",
            "source_name": "h",
        }
    )
    out = check(t)
    assert len(out.events_ok) == 1 and not out.rejected
    assert {s["source_id"] for s in out.sources_ok} == {"S1", "S2"}  # S9 is not cited
    assert len(out.observations_ok) == 11 and len(out.topics_ok) == 1


def test_numbers_that_do_not_add_up_are_rejected() -> None:
    assert "do not add up to recent_views" in why(check(mutated(recent_views=9999)))
    assert "baseline row does not match" in why(check(mutated(previous_views=5)))
    assert "growth_percentage" in why(check(mutated(growth_percentage=9999.0)))
    t = good()
    t["observations"] = t["observations"][1:]  # one day missing
    assert "do not cover the recent window" in why(check(t))


def test_scores_and_text_are_checked() -> None:
    assert "trend_score" in why(check(mutated(trend_score=140.0)))
    assert "confidence_score" in why(check(mutated(confidence_score=-1)))
    assert "trend_reason" in why(check(mutated(trend_reason="<script>x</script>")))
    assert "trend_status" in why(check(mutated(trend_status="exploding")))


def test_windows_must_be_complete_and_the_telecast_must_start_today() -> None:
    assert "not complete yet" in why(
        check(mutated(window_end="2026-12-09", window_start="2026-11-30"))
    )
    assert "telecast window" in why(
        check(mutated(telecast_start="2026-12-10", telecast_end="2026-12-19"))
    )
    assert "telecast window" in why(check(mutated(telecast_end="2026-12-30")))


def test_a_state_needs_the_confidence_and_a_signal() -> None:
    weak = json.dumps(
        {
            "google_trends": {"IN-TN": 40},
            "state_news": [],
            "confidence_by_state": {"IN-TN": 0.5},
        }
    )
    assert "named with confidence below" in why(check(mutated(geo_signals=weak)))
    bare = json.dumps({"confidence_by_state": {"IN-TN": 0.9}})
    assert "no Google Trends, state-news or state-trending signal" in why(
        check(mutated(geo_signals=bare))
    )
    assert "region_code" in why(check(mutated(region_code="Tamil Nadu")))
    assert not check(
        mutated(region_code="IN", geo_signals="{}")
    ).rejected  # country level needs no evidence


def test_an_ambiguous_state_pair_is_allowed_but_flagged() -> None:
    sig = json.dumps(
        {
            "google_trends": {"IN-AP": 100, "IN-TG": 98},
            "state_news": [],
            "confidence_by_state": {"IN-AP": 0.8, "IN-TG": 0.78},
        }
    )
    out = check(mutated(region_code="IN-AP|IN-TG", geo_signals=sig))
    assert len(out.events_ok) == 1 and any("ambiguous" in w for w in out.warnings)


def test_sources_must_exist_be_https_and_vetted() -> None:
    assert "does not exist" in why(
        check(mutated(evidence_source_ids=json.dumps(["S1", "S404"])))
    )
    assert "no page-view source" in why(
        check(mutated(evidence_source_ids=json.dumps(["S2"])))
    )
    t = good()
    t["sources"][1]["source_url"] = "https://evil.example.com/a"
    assert "outside the allow-list" in why(check(t))
    t = good()
    t["sources"][1]["source_url"] = "http://www.thehindu.com/a"
    assert "not an https URL" in why(check(t))


def test_search_and_google_news_links_are_warnings_not_rejections() -> None:
    out = check(mutated(evidence_source_ids=json.dumps(["S1", "S3"])))
    assert len(out.events_ok) == 1 and any(
        "outside the allow-list" in w for w in out.warnings
    )


def test_an_unexplained_trend_passes_with_a_warning() -> None:
    out = check(mutated(evidence_source_ids=json.dumps(["S1"])))
    assert len(out.events_ok) == 1 and any("unexplained" in w for w in out.warnings)


def test_a_duplicate_event_for_a_topic_and_language_is_rejected() -> None:
    t = good()
    t["events"].append({**t["events"][0], "event_id": "E2"})
    out = check(t)
    assert len(out.events_ok) == 1 and "two events for the same topic" in why(out)


def test_the_checked_events_are_written_to_the_store() -> None:
    ctx = make_context(store=Store(), settings={"allowed_domains": DOMAINS})
    CheckWebTrends().run(CheckInput(as_of_date=TODAY, **good()), ctx)
    assert (
        ctx.store.query("SELECT COUNT(*) AS n FROM clean.trend_events_checked")[0]["n"]
        == 1
    )
