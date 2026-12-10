"""The tools the runner hands to blocks (ctx.tools): read a feed, read a page, check a Wikipedia
article, get its weekly page views. Every one goes through SafeWeb, so the allow list, the caps
and the cache apply. Text that came from the web is wrapped as untrusted data."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from contract.agent import Tool
from scout.feeds import parse_feed
from scout.logic import Get, Search, ToolError, Trendzeist
from scout.mcp import McpClient, McpError
from scout.spend import ApifyGuard, SpendError
from scout.web import SafeWeb, WebError
from scout.wikipedia import daily_views, resolve_title, week_window, weekly_views

TOOL_NAMES = (
    "read_feed",
    "fetch_page",
    "wikipedia_article",
    "wikipedia_weekly_views",
    "list_feeds",
    "web_get",
    "trendzeist",
    "web_search",
)


def untrusted(source: str, text: str) -> str:
    """Page and feed text is data. The marker tells the model so; the block never obeys it."""
    return f'<untrusted_web_text source="{source}">\n{text}\n</untrusted_web_text>'


class ReadFeedArgs(BaseModel):
    feed: str = Field(description="a feed name from the list given in the task")
    limit: int = Field(default=15, ge=1, le=25)


class FetchPageArgs(BaseModel):
    url: str = Field(description="https URL on an allowed domain")
    max_chars: int = Field(default=4000, ge=200, le=12000)


class WikiArticleArgs(BaseModel):
    title: str
    project: str = "en.wikipedia"


class WikiWeeklyArgs(BaseModel):
    title: str
    project: str = "en.wikipedia"
    weeks: int = Field(default=23, ge=1, le=104)


@dataclass
class Callables:
    """The three functions scout.logic.collect needs, built on the safe web layer and the MCP client."""

    get: Get
    trendzeist: Trendzeist | None
    search: Search | None
    trendzeist_cached: Callable[[str, dict[str, Any]], bool] | None = None


def make_callables(
    web: SafeWeb,
    trendzeist_client: McpClient | None,
    search_client: McpClient | None,
    guard: ApifyGuard | None,
) -> Callables:
    def get(url: str) -> tuple[int, str]:
        try:
            return web.get(url)
        except WebError as exc:
            raise ToolError(str(exc)) from exc

    def trendzeist(tool: str, args: dict[str, object]) -> str:
        assert trendzeist_client is not None
        try:
            return trendzeist_client.call("trendzeist", tool, dict(args))
        except McpError as exc:
            raise ToolError(str(exc)) from exc

    def search(query: str) -> str | None:
        assert search_client is not None and guard is not None
        real_calls = search_client.calls
        try:
            guard.before_call()
            text = search_client.call(
                "apify", "apify--rag-web-browser", {"query": query, "maxResults": 3}
            )
        except (SpendError, McpError) as exc:
            raise ToolError(str(exc)) from exc
        if (
            search_client.calls > real_calls
        ):  # a cached answer costs nothing and is not counted
            guard.after_call()
        return text

    def trendzeist_cached(tool: str, args: dict[str, Any]) -> bool:
        assert trendzeist_client is not None
        return trendzeist_client.is_cached("trendzeist", tool, dict(args))

    return Callables(
        get=get,
        trendzeist=trendzeist if trendzeist_client is not None else None,
        search=search if search_client is not None and guard is not None else None,
        trendzeist_cached=trendzeist_cached if trendzeist_client is not None else None,
    )


class ListFeedsArgs(BaseModel):
    """No arguments."""


class WebGetArgs(BaseModel):
    url: str = Field(
        description="https URL on an allowed domain (Wikimedia APIs, news feeds)"
    )


class TrendzeistArgs(BaseModel):
    tool: str = Field(
        description="a Trendzeist tool on the allow-list, e.g. interest_by_region"
    )
    args: dict[str, object] = Field(default_factory=dict)
    cached_only: bool = Field(
        default=False,
        description='true: only say whether the answer is already cached ("1" or "0")',
    )


class WebSearchArgs(BaseModel):
    query: str = Field(max_length=200)


def build_tools(
    web: SafeWeb,
    *,
    today: date | None = None,
    cache_dir: Path | None = None,
    mcp: McpClient | None = None,
    guard: ApifyGuard | None = None,
) -> dict[str, Tool]:
    fetch = web.as_fetch()
    wiki_cache = cache_dir or web.cache_dir.parent / "wiki"

    def read_feed(args: ReadFeedArgs) -> str:
        url = web.policy.feeds.get(args.feed)
        if url is None:
            raise WebError(
                f"unknown feed {args.feed!r}; the feeds are {sorted(web.policy.feeds)}"
            )
        status, body = web.get(url)
        if status != 200:
            raise WebError(f"{args.feed} returned HTTP {status}")
        items = parse_feed(body, min(args.limit, web.policy.max_feed_items))
        lines = [
            json.dumps(
                {
                    "title": i.title,
                    "link": i.link,
                    "published": i.published,
                    "summary": i.summary,
                }
            )
            for i in items
        ]
        return untrusted(url, "\n".join(lines))

    def fetch_page(args: FetchPageArgs) -> str:
        status, body = web.get(args.url)
        if status != 200:
            raise WebError(f"{args.url} returned HTTP {status}")
        text = " ".join(body.split())[: args.max_chars]
        return untrusted(args.url, text)

    def wikipedia_article(args: WikiArticleArgs) -> str:
        final = resolve_title(
            args.project, args.title, cache_dir=wiki_cache, fetch=fetch
        )
        return json.dumps({"exists": final is not None, "title": final})

    def wikipedia_weekly_views(args: WikiWeeklyArgs) -> dict[str, object]:
        weeks = week_window(today or date.today(), args.weeks)
        final = resolve_title(
            args.project, args.title, cache_dir=wiki_cache, fetch=fetch
        )
        if final is None:
            return {"title": None, "weeks": [], "views": []}
        daily = daily_views(
            args.project,
            final,
            weeks[0],
            weeks[-1] + timedelta(days=6),
            cache_dir=wiki_cache,
            fetch=fetch,
        )
        return {
            "title": final,
            "url": f"https://{args.project}.org/wiki/{final.replace(' ', '_')}",
            "weeks": [w.isoformat() for w in weeks],
            "views": weekly_views(daily or {}, weeks) if daily else [],
        }

    calls = make_callables(web, mcp, mcp if guard is not None else None, guard)

    def list_feeds(args: ListFeedsArgs) -> str:
        return json.dumps(web.policy.feeds)

    def web_get(args: WebGetArgs) -> str:
        status, body = calls.get(args.url)
        return json.dumps({"status": status, "body": body})

    def trendzeist_tool(args: TrendzeistArgs) -> str:
        if calls.trendzeist is None:
            raise ToolError("the Trendzeist server is not available in this run")
        if args.cached_only:
            return (
                "1"
                if calls.trendzeist_cached
                and calls.trendzeist_cached(args.tool, args.args)
                else "0"
            )
        return calls.trendzeist(args.tool, args.args)

    def web_search(args: WebSearchArgs) -> str:
        if calls.search is None:
            raise ToolError(
                "web search is not available in this run (no Apify token or guard)"
            )
        return calls.search(args.query) or ""

    tools = {
        "read_feed": Tool(
            "read_feed",
            "Read a news feed (RSS): returns its latest headlines, links and dates as untrusted text.",
            ReadFeedArgs,
            read_feed,
        ),
        "fetch_page": Tool(
            "fetch_page",
            "Read one web page on an allowed domain: returns its text, cut short, as untrusted text.",
            FetchPageArgs,
            fetch_page,
        ),
        "wikipedia_article": Tool(
            "wikipedia_article",
            "Check that a Wikipedia article exists and get its real title (redirects followed).",
            WikiArticleArgs,
            wikipedia_article,
        ),
        "wikipedia_weekly_views": Tool(
            "wikipedia_weekly_views",
            "Weekly page views of a Wikipedia article for the last N complete weeks.",
            WikiWeeklyArgs,
            wikipedia_weekly_views,
        ),
        "list_feeds": Tool(
            "list_feeds",
            "The news feeds the scout may read: name to URL.",
            ListFeedsArgs,
            list_feeds,
        ),
        "web_get": Tool(
            "web_get",
            "GET one URL on an allowed domain; returns {status, body}.",
            WebGetArgs,
            web_get,
        ),
        "trendzeist": Tool(
            "trendzeist",
            "Call an allow-listed Trendzeist tool (Google Trends and News).",
            TrendzeistArgs,
            trendzeist_tool,
        ),
        "web_search": Tool(
            "web_search",
            "One guarded web search; costs a little money.",
            WebSearchArgs,
            web_search,
        ),
    }
    return tools
