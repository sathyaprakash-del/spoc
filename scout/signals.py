"""Pure functions (no network, no files) for turning tool output into signals.

Used by scout/trends.py (the CSV job) and by the collect_web_trends block, so both score and place
a trend the same way.

State attribution ("language is not place"). Page views only say which language edition read a topic.
A state is named only when independent signals agree:

    prior            the topic's language is spoken there            0.30  (Tamil -> TN; Telugu -> AP and TG)
    google_trends    Google Trends interest in that state            0.75 x (state index / 100), if index >= 30
    state_trending   the topic is on that state's "trending now"     0.60
    state_news       a headline in that state's news section         0.40

    confidence(state) = 1 - product(1 - signal)

A state becomes the region_code at 0.70 or more and a clear lead (0.10) over the other candidate state.
Two candidates both at 0.70 with no clear lead are reported as ambiguous ("IN-TG|IN-AP"), never guessed.
Below 0.70 the region stays "IN" and the signals are kept, so a reader can see why.
The weights are starting assumptions: check them on real topics before trusting them.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

CANDIDATES = {"ta": ["IN-TN"], "te": ["IN-TG", "IN-AP"]}
STATE_FEEDS = {
    "the_hindu_tamil_nadu": "IN-TN",
    "dtnext_tamil_nadu": "IN-TN",
    "the_hindu_telangana": "IN-TG",
    "the_hindu_andhra_pradesh": "IN-AP",
}
PRIOR = 0.30
GT_MAX = 0.75
GT_MIN_INDEX = 30
NEWS = 0.40
TRENDING = 0.60
THRESHOLD = 0.70
LEAD = 0.10


@dataclass
class GeoResult:
    region_code: str
    confidence: float
    ambiguous: bool
    signals: dict[str, Any] = field(default_factory=dict)


def parse_regions(text: str) -> dict[str, int]:
    """Trendzeist interest_by_region output -> {"IN-TN": 88, ...} (the index runs 0-100 across states)."""
    out: dict[str, int] = {}
    try:
        data = json.loads(text)
    except ValueError:
        return out
    for r in data.get("regions", []):
        values = list((r.get("values") or {}).values())
        if r.get("geo_code") and values:
            out[str(r["geo_code"])] = int(values[0])
    return out


def parse_news(text: str) -> tuple[int, list[dict[str, str]]]:
    """Trendzeist news_coverage output -> (articles_total, headlines with title, publisher, url, published)."""
    try:
        data = json.loads(text)
    except ValueError:
        return 0, []
    heads = [
        {k: str(h.get(k, "")) for k in ("title", "publisher", "url", "published")}
        for h in data.get("headlines", [])
    ]
    return int(data.get("articles_total") or 0), heads


_RESULT = re.compile(
    r'\\"searchResult\\":\{\\"title\\":\\"(.*?)\\",\\"description\\":\\"(.*?)\\",\\"url\\":\\"(https?://.*?)\\"'
)


def parse_apify_results(text: str) -> list[dict[str, str]]:
    """Apify rag-web-browser output -> [{title, description, url}] (works on cut-off output too)."""
    out: list[dict[str, str]] = []
    try:
        body = json.loads(json.loads(text)["body"])
        for item in body:
            sr = item.get("searchResult") or {}
            if sr.get("url"):
                out.append(
                    {k: str(sr.get(k, "")) for k in ("title", "description", "url")}
                )
        return out
    except (ValueError, KeyError, TypeError):
        pass
    for title, description, url in _RESULT.findall(text):
        out.append(
            {
                "title": _unescape(title),
                "description": _unescape(description),
                "url": url,
            }
        )
    return out


def _unescape(value: str) -> str:
    try:
        return str(json.loads('"' + value.replace('\\"', '"') + '"'))
    except ValueError:
        return value


def attribute_state(
    language: str,
    google_regions: dict[str, int],
    feed_states: list[str],
    trending_states: list[str] | None = None,
) -> GeoResult:
    """Place a topic in a state from independent signals (see the module docstring)."""
    candidates = CANDIDATES.get(language, [])
    scores: dict[str, float] = {}
    trending = set(trending_states or [])
    detail: dict[str, Any] = {
        "prior": PRIOR,
        "google_trends": {},
        "state_news": sorted(set(feed_states)),
        "state_trending": sorted(trending & set(candidates)),
    }
    for state in candidates:
        index = google_regions.get(state, 0)
        gt = GT_MAX * index / 100 if index >= GT_MIN_INDEX else 0.0
        news = NEWS if state in feed_states else 0.0
        detail["google_trends"][state] = index
        trend = TRENDING if state in trending else 0.0
        scores[state] = round(1 - (1 - PRIOR) * (1 - gt) * (1 - news) * (1 - trend), 3)
    if not scores:
        return GeoResult("IN", 0.0, False, detail)
    ranked = sorted(scores, key=lambda s: scores[s], reverse=True)
    best = ranked[0]
    strong = [s for s in ranked if scores[s] >= THRESHOLD]
    detail["confidence_by_state"] = scores
    if not strong:
        return GeoResult("IN", scores[best], False, detail)
    if len(strong) > 1 and scores[strong[0]] - scores[strong[1]] < LEAD:
        return GeoResult("|".join(sorted(strong)), scores[best], True, detail)
    return GeoResult(strong[0], scores[strong[0]], False, detail)


def growth_score(
    recent: int, baseline: int, days_above: int, days: int, floor: int = 50
) -> float:
    """0-100. Rise over the baseline on a log scale (20x = 100), nudged by volume and persistence."""
    ratio = recent / max(baseline, floor)
    if ratio <= 1:
        return 0.0
    rise = min(100.0, 100 * math.log2(ratio) / math.log2(20))
    volume = min(100.0, max(0.0, 25 * math.log10(max(recent, 1) / 100)))
    persistence = days_above / max(days, 1)
    return round(min(100.0, (0.8 * rise + 0.2 * volume) * (0.7 + 0.3 * persistence)), 1)


def combine(signals: dict[str, tuple[float, float]]) -> float:
    """Weighted mean of the signals that exist: {name: (score 0-100, weight)}; weights are rescaled."""
    total = sum(w for _, w in signals.values())
    if total == 0:
        return 0.0
    return round(sum(s * w for s, w in signals.values()) / total, 1)


@dataclass
class TrendingItem:
    query: str
    traffic: str
    news_title: str
    news_url: str
    news_source: str


def parse_trending_rss(text: str, limit: int = 25) -> list[TrendingItem]:
    """Google's "trending now" RSS (trends.google.com/trending/rss?geo=IN-TN) -> what is trending there now."""
    out: list[TrendingItem] = []
    for block in re.findall(r"<item>(.*?)</item>", text, re.S):
        title = re.search(r"<title>(.*?)</title>", block, re.S)
        if not title:
            continue
        traffic = re.search(
            r"<ht:approx_traffic>(.*?)</ht:approx_traffic>", block, re.S
        )
        n_title = re.search(
            r"<ht:news_item_title>(.*?)</ht:news_item_title>", block, re.S
        )
        n_url = re.search(r"<ht:news_item_url>(.*?)</ht:news_item_url>", block, re.S)
        n_src = re.search(
            r"<ht:news_item_source>(.*?)</ht:news_item_source>", block, re.S
        )
        out.append(
            TrendingItem(
                query=_clean(title.group(1)),
                traffic=_clean(traffic.group(1)) if traffic else "",
                news_title=_clean(n_title.group(1)) if n_title else "",
                news_url=_clean(n_url.group(1)) if n_url else "",
                news_source=_clean(n_src.group(1)) if n_src else "",
            )
        )
        if len(out) >= limit:
            break
    return out


def _clean(value: str) -> str:
    import html

    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(value))).strip()


def matches_query(names: list[str], query: str) -> bool:
    """A trending query names the topic when one contains the other (both at least 4 letters)."""
    q = query.lower().strip()
    if len(q) < 4:
        return False
    return any(len(n) >= 4 and (n.lower() in q or q in n.lower()) for n in names)


@dataclass
class WikiFacts:
    intro: str = ""
    edits: int = 0
    wikidata_id: str = ""


def parse_wikipedia_facts(text: str) -> WikiFacts:
    """MediaWiki action API (extracts + revisions + pageprops) for one article."""
    try:
        pages = json.loads(text).get("query", {}).get("pages", {})
    except ValueError:
        return WikiFacts()
    page: dict[str, Any] = next(iter(pages.values()), {})
    revisions = page.get("revisions") or []
    return WikiFacts(
        intro=" ".join(str(page.get("extract", "")).split())[:400],
        edits=len(revisions),
        wikidata_id=str((page.get("pageprops") or {}).get("wikibase_item", "")),
    )


def _claim_dates(claims: dict[str, Any], prop: str) -> list[str]:
    dates: list[str] = []
    for c in claims.get(prop, []):
        value = (
            ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
        ).get("time", "")
        m = re.match(r"^[+-](\d{4})-(\d{2})-(\d{2})", str(value))
        if m and m.group(2) != "00" and m.group(3) != "00":
            dates.append(f"{m.group(1)}-{m.group(2)}-{m.group(3)}")
    return dates


def parse_wikidata_dates(text: str, entity: str) -> dict[str, list[str]]:
    """Wikidata wbgetentities -> {"death": [...], "release": [...]} (P570 date of death, P577 publication date)."""
    try:
        claims = json.loads(text).get("entities", {}).get(entity, {}).get("claims", {})
    except ValueError:
        return {}
    return {
        "death": _claim_dates(claims, "P570"),
        "release": _claim_dates(claims, "P577"),
    }
