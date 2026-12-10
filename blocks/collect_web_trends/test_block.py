"""collect_web_trends with fake tools (no network, no keys): the whole Tamil trend path end to end."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

import pytest
from pydantic import BaseModel

from contract.agent import Tool
from contract.block import make_context
from contract.model import FakeModel
from contract.store import Store

from .block import CollectInput, CollectWebTrends

TODAY = date(2026, 12, 9)
RECENT_START = date(2026, 11, 29)
LINK = "https://www.thehindu.com/entertainment/movies/rising-film/article1.ece"


class UrlArgs(BaseModel):
    url: str


class NoArgs(BaseModel):
    pass


class TzArgs(BaseModel):
    tool: str
    args: dict[str, Any] = {}
    cached_only: bool = False


class QueryArgs(BaseModel):
    query: str


def views_for(title: str, day: date) -> int:
    if title == "Rising_Film":
        return 150 if day >= RECENT_START else 20
    return 100  # Steady: always the same


def web_get(args: UrlArgs) -> str:
    url = args.url
    top = re.search(r"/top/ta\.wikipedia/all-access/(\d{4})/(\d{2})/(\d{2})", url)
    if top:
        day = date(int(top[1]), int(top[2]), int(top[3]))
        articles = [
            {"article": t, "views": views_for(t, day)}
            for t in ("Rising_Film", "Steady")
        ]
        articles.append({"article": "Main_Page", "views": 99999})
        return json.dumps(
            {"status": 200, "body": json.dumps({"items": [{"articles": articles}]})}
        )
    per = re.search(r"/user/([^/]+)/daily/(\d{8})/(\d{8})", url)
    if per:
        d0 = date(int(per[2][:4]), int(per[2][4:6]), int(per[2][6:]))
        d1 = date(int(per[3][:4]), int(per[3][4:6]), int(per[3][6:]))
        items = []
        d = d0
        while d <= d1:
            items.append({"timestamp": f"{d:%Y%m%d}00", "views": views_for(per[1], d)})
            d += timedelta(days=1)
        return json.dumps({"status": 200, "body": json.dumps({"items": items})})
    if "wikidata.org/w/api.php" in url:
        claims = {
            "P577": [
                {
                    "mainsnak": {
                        "datavalue": {"value": {"time": "+2026-12-15T00:00:00Z"}}
                    }
                }
            ]
        }
        return json.dumps(
            {
                "status": 200,
                "body": json.dumps({"entities": {"Q1": {"claims": claims}}}),
            }
        )
    if "prop=extracts" in url:
        page = {
            "extract": "Rising Film is a 2026 Tamil film.",
            "revisions": [{"timestamp": "2026-12-01T00:00:00Z"}] * 6,
            "pageprops": {"wikibase_item": "Q1"},
        }
        return json.dumps(
            {"status": 200, "body": json.dumps({"query": {"pages": {"1": page}}})}
        )
    if "geo=IN-TN" in url:
        item = (
            "<item><title>Rising Film</title><ht:approx_traffic>2000+</ht:approx_traffic>"
            "<ht:news_item_title>Rising Film trailer</ht:news_item_title>"
            "<ht:news_item_url>https://www.thehindu.com/t.ece</ht:news_item_url>"
            "<ht:news_item_source>The Hindu</ht:news_item_source></item>"
        )
        return json.dumps(
            {"status": 200, "body": f"<rss><channel>{item}</channel></rss>"}
        )
    if "w/api.php" in url:
        body = {
            "query": {
                "pages": {"1": {"langlinks": [{"lang": "en", "*": "Rising Film"}]}}
            }
        }
        return json.dumps({"status": 200, "body": json.dumps(body)})
    if "the_hindu_tamil_nadu" in url or "tamil-nadu" in url:
        rss = f"<rss><channel><item><title>Rising Film teaser out</title><link>{LINK}</link><pubDate>today</pubDate></item></channel></rss>"
        return json.dumps({"status": 200, "body": rss})
    return json.dumps({"status": 404, "body": ""})


FEEDS = {
    "the_hindu_tamil_nadu": "https://www.thehindu.com/news/national/tamil-nadu/feeder/default.rss",
    "trending_in_tn": "https://trends.google.com/trending/rss?geo=IN-TN",
}


def list_feeds(args: NoArgs) -> str:
    return json.dumps(FEEDS)


def trendzeist(args: TzArgs) -> str:
    if args.cached_only:
        return "0"
    if args.tool == "interest_by_region":
        regions = [
            {"region": "Tamil Nadu", "geo_code": "IN-TN", "values": {"Rising Film": 90}}
        ]
        return json.dumps({"regions": regions})
    heads = [
        {
            "title": "Rising Film trailer",
            "publisher": "Sacnilk",
            "url": "https://news.google.com/rss/articles/x",
            "published": "today",
        }
    ]
    return json.dumps({"articles_total": 12, "headlines": heads})


def tools(*, with_tz: bool = True) -> dict[str, Tool]:
    t = {
        "web_get": Tool("web_get", "get", UrlArgs, web_get),
        "list_feeds": Tool("list_feeds", "feeds", NoArgs, list_feeds),
    }
    if with_tz:
        t["trendzeist"] = Tool("trendzeist", "tz", TzArgs, trendzeist)
        t["web_search"] = Tool("web_search", "search", QueryArgs, lambda a: "")
    return t


def run(
    model: FakeModel | None = None, settings: dict[str, Any] | None = None, **kw: Any
) -> Any:
    ctx = make_context(
        store=Store(),
        model=model,
        settings={"languages": ["ta"], "min_views": 100, **(settings or {})},
        tools=kw.get("tools", tools()),
    )
    return CollectWebTrends().run(CollectInput(as_of_date=TODAY), ctx), ctx


def test_a_rising_article_becomes_an_event_in_the_right_state_with_evidence() -> None:
    result, ctx = run(settings={"use_model": False})
    out = result.output
    assert len(out.events) == 1 and len(out.topics) == 1
    e = out.events[0]
    assert e["region_code"] == "IN-TN" and e["trend_status"] == "rising"
    assert e["recent_views"] == 1500 and e["previous_views"] == 200
    assert e["telecast_start"] == "2026-12-09" and e["telecast_end"] == "2026-12-18"
    assert (
        out.topics[0]["canonical_name"] == "Rising Film"
    )  # from the English language link
    kinds = {s["source_type"] for s in out.sources}
    assert {"wikipedia_pageviews", "news_feed", "news_google"} <= kinds
    assert out.states_found == 1 and out.unexplained == 0
    assert ctx.store.query("SELECT COUNT(*) AS n FROM clean.trend_events")[0]["n"] == 1


def test_observations_keep_each_metric_type_separate() -> None:
    out = run(settings={"use_model": False})[0].output
    by_type: dict[str, int] = {}
    for o in out.observations:
        by_type[o["metric_type"]] = by_type.get(o["metric_type"], 0) + 1
    assert by_type == {
        "wikipedia_pageviews": 11,
        "google_trends_region": 1,
        "google_news_articles": 1,
    }


def test_the_steady_article_and_the_main_page_are_not_trends() -> None:
    out = run(settings={"use_model": False})[0].output
    assert all(
        t["canonical_name"] != "Steady" and "Main" not in t["canonical_name"]
        for t in out.topics
    )


def test_without_trendzeist_the_trending_list_and_state_news_still_place_the_state() -> (
    None
):
    out = run(settings={"use_model": False}, tools=tools(with_tz=False))[0].output
    e = out.events[0]
    sig = json.loads(e["geo_signals"])
    assert sig["state_news"] == ["IN-TN"] and sig["state_trending"] == ["IN-TN"]
    assert e["region_code"] == "IN-TN"  # 0.3 + news 0.4 + trending 0.6 -> 0.83


def test_without_any_state_signal_the_region_stays_at_country_level(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("blocks.collect_web_trends.test_block.FEEDS", {})
    out = run(settings={"use_model": False}, tools=tools(with_tz=False))[0].output
    assert out.events[0]["region_code"] == "IN"


def test_free_facts_explain_a_trend_and_the_trending_list_is_saved_as_a_snapshot() -> (
    None
):
    out = run(settings={"use_model": False}, tools=tools(with_tz=False))[0].output
    kinds = {s["source_type"] for s in out.sources}
    assert {"wikipedia_facts", "wikidata", "google_trending"} <= kinds
    wd = next(s for s in out.sources if s["source_type"] == "wikidata")
    assert "Release date 2026-12-15" in wd["article_title"]
    assert [x["query"] for x in out.snapshots] == ["Rising Film"] and out.snapshots[0][
        "list_region"
    ] == "IN-TN"
    assert (
        out.snapshots[0]["approx_traffic"] == "2000+"
        and out.snapshots[0]["snapshot_date"] == "2026-12-09"
    )
    edits = json.loads(out.events[0]["signals"])["discussion_frequency"][
        "wikipedia_edits"
    ]
    assert edits == 6


def test_the_model_labels_the_topic_but_cannot_set_numbers_or_the_state() -> None:
    reply = json.dumps(
        {"items": [{
            "key": "Rising Film", "category": "film", "film_relevance": "high", "film_themes": ["courtroom"],
            "reason": "Teaser released.", "evidence_n": 0,
            "trend_score": 100, "region_code": "IN-AP", "recent_views": 999999,
        }]}
    )  # fmt: skip
    out = run(FakeModel([reply, reply]))[
        0
    ].output  # a first pass for relevance, then the final labels
    e, t = out.events[0], out.topics[0]
    assert (
        t["category"] == "film"
        and t["film_relevance"] == "high"
        and "courtroom" in t["film_themes"]
    )
    assert e["trend_reason"] == "Teaser released."
    assert (
        e["region_code"] == "IN-TN"
        and e["recent_views"] == 1500
        and e["trend_score"] < 100
    )


def test_a_failing_model_still_returns_the_trends_with_unknown_categories() -> None:
    out = run(FakeModel([]))[0].output
    assert out.events[0]["category"] == "unknown"


def test_the_web_tools_are_required_and_languages_are_checked() -> None:
    with pytest.raises(ValueError, match="needs the web_get tool"):
        run(tools={})
    with pytest.raises(ValueError, match="unknown languages"):
        run(settings={"languages": ["fr"]})
