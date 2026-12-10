"""check_web_trends: rules, not trust.

The collector (code plus a model) produces four tables. This block re-checks the events on its own:

- the numbers are consistent: the daily page views add up to the event's recent views, the baseline row
  equals previous_views, and the growth percentage is what those two give;
- the windows are right: the recent window ends before today, the telecast window starts today and has
  the same length;
- a state is named only with the evidence the rule demands (confidence at or above the minimum, from
  signals that are present), and "IN-TG|IN-AP" is the only way to say "one of these two";
- every source an event cites exists, and one of them is its page-view source;
- scores and confidences are in range, text carries no markup.

An event that fails any rule is dropped with its reasons. Things that are odd but possible (a trend no
headline explains, a web-search link on an unvetted domain) are warnings.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult

MARKUP = re.compile(r"[\x00-\x1f\x7f<>]")
REGION = re.compile(r"^IN(-[A-Z]{2})?(\|IN-[A-Z]{2})*$")
STATUSES = {"new", "rising"}
RELEVANCE = {"high", "medium", "low", ""}
GENRES = {
    "action",
    "animation",
    "comedy",
    "crime",
    "documentary",
    "drama",
    "family",
    "horror",
    "music",
    "sci-fi",
    "war",
    "western",
}
FLOOR = 50  # the same baseline floor the collector uses
VETTED = {"wikipedia_pageviews", "news_feed", "wikipedia_facts", "wikidata"}
EXPLAINING = {"news_feed", "news_google", "web_search", "wikidata", "google_trending"}


class Rejection(BaseModel):
    subject: str
    reasons: list[str]


class CheckInput(BaseModel):
    as_of_date: date
    topics: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    observations: list[dict[str, Any]] = Field(default_factory=list)
    events: list[dict[str, Any]] = Field(default_factory=list)


class CheckOutput(BaseModel):
    topics_ok: list[dict[str, Any]]
    sources_ok: list[dict[str, Any]]
    observations_ok: list[dict[str, Any]]
    events_ok: list[dict[str, Any]]
    rejected: list[Rejection]
    warnings: list[str]
    summary: str


class CheckSettings(BaseModel):
    days: int = Field(default=10, ge=3, le=30)
    min_state_confidence: float = Field(default=0.7, ge=0, le=1)
    allowed_domains: list[str] = Field(
        default_factory=lambda: [
            "thehindu.com", "indianexpress.com", "hindustantimes.com", "feedburner.com", "ndtv.com",
            "indiatimes.com", "bollywoodhungama.com", "oneindia.com", "dtnext.in", "deccanchronicle.com",
            "123telugu.com", "wikipedia.org", "wikimedia.org", "wikidata.org",
        ]
    )  # fmt: skip


def host_allowed(url: str, domains: list[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class CheckWebTrends(Block[CheckInput, CheckOutput]):
    name = "check_web_trends"
    input_model = CheckInput
    output_model = CheckOutput
    settings_model = CheckSettings

    def run(self, inputs: CheckInput, ctx: BlockContext) -> BlockResult[CheckOutput]:
        s = CheckSettings.model_validate(ctx.settings)
        today = inputs.as_of_date
        topics = {str(t["topic_id"]): t for t in inputs.topics}
        sources = {str(x["source_id"]): x for x in inputs.sources}
        daily: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
        baseline: dict[tuple[str, str], float] = {}
        for o in inputs.observations:
            if o.get("metric_type") != "wikipedia_pageviews":
                continue
            key = (str(o["topic_id"]), str(o["language_code"]))
            if o["period_start"] == o["period_end"]:
                daily[key][str(o["period_start"])] = num(o["metric_value"]) or 0.0
            else:
                baseline[key] = num(o["metric_value"]) or 0.0

        warnings: list[str] = []
        rejected: list[Rejection] = []
        good: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for e in inputs.events:
            name = topics.get(str(e.get("topic_id")), {}).get(
                "canonical_name", e.get("topic_id")
            )
            subject = f"{name} ({e.get('language_code')})"
            reasons, notes = self._check_event(
                e, today, s, topics, sources, daily, baseline
            )
            key = (str(e.get("topic_id")), str(e.get("language_code")))
            if key in seen:
                reasons.append("two events for the same topic and language")
            seen.add(key)
            warnings.extend(f"{subject}: {n}" for n in notes)
            if reasons:
                rejected.append(Rejection(subject=subject, reasons=reasons))
                ctx.decide(subject, "rejected", "; ".join(reasons))
            else:
                good.append(e)
                ctx.decide(
                    subject, "passed", f"{e['region_code']}, score {e['trend_score']}"
                )

        keep_topics = {str(e["topic_id"]) for e in good}
        keep_langs = {(str(e["topic_id"]), str(e["language_code"])) for e in good}
        keep_sources = {i for e in good for i in json.loads(e["evidence_source_ids"])}
        topics_ok = [t for t in inputs.topics if str(t["topic_id"]) in keep_topics]
        sources_ok = [x for x in inputs.sources if str(x["source_id"]) in keep_sources]
        observations_ok = [
            o
            for o in inputs.observations
            if (str(o["topic_id"]), str(o["language_code"])) in keep_langs
        ]
        unvetted = sum(1 for x in sources_ok if x["source_type"] not in VETTED)
        if unvetted:
            warnings.append(
                f"{unvetted} sources are search or Google News links on domains outside the allow-list"
            )
        if good:
            ctx.store.write("clean.trend_events_checked", good)
        summary = f"{len(good)} of {len(inputs.events)} trends passed; {len(rejected)} rejected, {len(warnings)} warnings"
        return ctx.result(
            CheckOutput(
                topics_ok=topics_ok,
                sources_ok=sources_ok,
                observations_ok=observations_ok,
                events_ok=good,
                rejected=rejected,
                warnings=warnings,
                summary=summary,
            )
        )

    @staticmethod
    def _check_event(
        e: dict[str, Any],
        today: date,
        s: CheckSettings,
        topics: dict[str, dict[str, Any]],
        sources: dict[str, dict[str, Any]],
        daily: dict[tuple[str, str], dict[str, float]],
        baseline: dict[tuple[str, str], float],
    ) -> tuple[list[str], list[str]]:
        reasons: list[str] = []
        notes: list[str] = []
        topic = topics.get(str(e.get("topic_id")))
        if topic is None:
            reasons.append("its topic is missing")
        else:
            if (
                MARKUP.search(str(topic.get("canonical_name", "")))
                or not str(topic.get("canonical_name", "")).strip()
            ):
                reasons.append(
                    "topic name is empty or has control characters or markup"
                )
            if str(topic.get("film_relevance", "")) not in RELEVANCE:
                reasons.append("film_relevance is not high, medium or low")
            if topic.get("film_relevance") in ("high", "medium"):
                y0, y1 = (
                    num(topic.get("archive_year_from")),
                    num(topic.get("archive_year_to")),
                )
                if (
                    topic.get("archive_genre") not in GENRES
                    or y0 is None
                    or y1 is None
                    or not 1950 <= y0 <= y1 <= 2025
                ):
                    notes.append(
                        "no usable archive genre and years: it cannot be turned into a pipeline topic"
                    )
        if e.get("trend_status") not in STATUSES:
            reasons.append(
                f"trend_status {e.get('trend_status')!r} is not new or rising"
            )
        for field_name, low, high in (
            ("trend_score", 0, 100), ("regional_relevance_score", 0, 100), ("confidence_score", 0, 1), ("geo_confidence", 0, 1),
        ):  # fmt: skip
            v = num(e.get(field_name))
            if v is None or not low <= v <= high:
                reasons.append(f"{field_name} is not a number from {low} to {high}")
        reason_text = str(e.get("trend_reason", ""))
        if (
            not reason_text.strip()
            or len(reason_text) > 300
            or MARKUP.search(reason_text)
        ):
            reasons.append(
                "trend_reason is empty, too long, or has control characters or markup"
            )

        # windows
        try:
            w_start, w_end = (
                date.fromisoformat(e["window_start"]),
                date.fromisoformat(e["window_end"]),
            )
            t_start, t_end = (
                date.fromisoformat(e["telecast_start"]),
                date.fromisoformat(e["telecast_end"]),
            )
            ev_start = date.fromisoformat(e["event_start"])
        except (KeyError, ValueError):
            reasons.append("a window or event date is missing or does not parse")
            return reasons, notes
        if (w_end - w_start).days != s.days - 1:
            reasons.append(f"the recent window is not {s.days} days")
        if w_end >= today:
            reasons.append(
                "the recent window is not complete yet (it must end before today)"
            )
        if t_start != today or (t_end - t_start) != timedelta(days=s.days - 1):
            reasons.append(
                f"the telecast window must be the {s.days} days starting today"
            )
        if not w_start <= ev_start <= w_end:
            reasons.append("event_start is outside the recent window")

        # numbers that must add up
        key = (str(e.get("topic_id")), str(e.get("language_code")))
        days = daily.get(key, {})
        expected_days = {
            (w_start + timedelta(days=i)).isoformat() for i in range(s.days)
        }
        recent, previous = num(e.get("recent_views")), num(e.get("previous_views"))
        if set(days) != expected_days:
            reasons.append("the daily page-view rows do not cover the recent window")
        elif recent is None or abs(sum(days.values()) - recent) > 0.5:
            reasons.append("daily page views do not add up to recent_views")
        if (
            previous is None
            or key not in baseline
            or abs(baseline[key] - previous) > 0.5
        ):
            reasons.append("the baseline row does not match previous_views")
        elif recent is not None:
            growth = round((recent / max(previous, FLOOR) - 1) * 100, 1)
            got = num(e.get("growth_percentage"))
            if got is None or abs(got - growth) > 0.2:
                reasons.append(
                    f"growth_percentage {e.get('growth_percentage')} is not what the views give ({growth})"
                )

        # the place
        region = str(e.get("region_code", ""))
        if not REGION.match(region):
            reasons.append(f"region_code {region!r} is not IN, IN-XX or IN-XX|IN-YY")
        else:
            try:
                geo = json.loads(e.get("geo_signals") or "{}")
            except ValueError:
                geo = {}
                reasons.append("geo_signals is not JSON")
            by_state = geo.get("confidence_by_state", {})
            states = [r for r in region.split("|") if r.startswith("IN-")]
            for st in states:
                if (num(by_state.get(st)) or 0.0) < s.min_state_confidence:
                    reasons.append(
                        f"{st} is named with confidence below {s.min_state_confidence}"
                    )
            if len(states) > 1:
                notes.append(f"state is ambiguous ({region})")
            if states and not (
                any((geo.get("google_trends") or {}).values())
                or geo.get("state_news")
                or geo.get("state_trending")
            ):
                reasons.append(
                    "a state is named with no Google Trends, state-news or state-trending signal"
                )

        # sources
        try:
            ids = json.loads(e.get("evidence_source_ids") or "[]")
        except ValueError:
            ids = []
            reasons.append("evidence_source_ids is not JSON")
        cited = [sources.get(i) for i in ids]
        if not ids or any(c is None for c in cited):
            reasons.append("a cited source does not exist")
        else:
            real = [c for c in cited if c is not None]
            if not any(c["source_type"] == "wikipedia_pageviews" for c in real):
                reasons.append("no page-view source is cited")
            if not any(c["source_type"] in EXPLAINING for c in real):
                notes.append(
                    "unexplained: no headline or search result supports the reason"
                )
            for c in real:
                url = str(c.get("source_url", ""))
                if not url.startswith("https://"):
                    reasons.append(f"source {c['source_id']} is not an https URL")
                elif c["source_type"] in VETTED and not host_allowed(
                    url, s.allowed_domains
                ):
                    reasons.append(
                        f"source {c['source_id']} is on a domain outside the allow-list"
                    )
        return reasons, notes
