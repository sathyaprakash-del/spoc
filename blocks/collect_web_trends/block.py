"""collect_web_trends: what is trending now for Tamil and Telugu readers, with a place and a reason.

The block gets its web access only through ctx.tools (the runner builds them, behind an allow-list, caps
and a cache), and its model through ctx.model. The work itself is in scout/logic.py, which has no
network, file or environment access: it receives three functions and returns tables.

What the model may do: label a topic and explain it from headlines it was given. What it cannot do:
write a number, name a state, or invent a source. Views, growth, scores and the state come from code;
a source is kept only if a tool returned it.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult
from scout.logic import PROJECTS, ToolError, collect


class CollectInput(BaseModel):
    as_of_date: date


class CollectOutput(BaseModel):
    topics: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    observations: list[dict[str, Any]]
    events: list[dict[str, Any]]
    snapshots: list[dict[str, Any]]
    weekly_history: list[dict[str, Any]]
    states_found: int
    unexplained: int
    summary: str


class CollectSettings(BaseModel):
    languages: list[str] = Field(default_factory=lambda: ["ta", "te"])
    days: int = Field(default=10, ge=3, le=30)
    use_model: bool = True
    min_views: int = Field(default=300, ge=0)
    min_growth_pct: float = Field(default=50.0, ge=0)
    max_topics: int = Field(default=25, ge=1, le=100)
    preselect: int = Field(default=60, ge=1, le=300)
    enrich_top: int = Field(default=10, ge=0, le=100)
    max_wait_s: float = Field(default=180.0, ge=0, le=900)


class CollectWebTrends(Block[CollectInput, CollectOutput]):
    name = "collect_web_trends"
    input_model = CollectInput
    output_model = CollectOutput
    settings_model = CollectSettings

    def run(
        self, inputs: CollectInput, ctx: BlockContext
    ) -> BlockResult[CollectOutput]:
        s = CollectSettings.model_validate(ctx.settings)
        unknown = [lang for lang in s.languages if lang not in PROJECTS]
        if unknown:
            raise ValueError(
                f"unknown languages {unknown}; supported: {sorted(PROJECTS)}"
            )
        for needed in ("web_get", "list_feeds"):
            if needed not in ctx.tools:
                raise ValueError(
                    f"collect_web_trends needs the {needed} tool: list web_get and list_feeds "
                    "(and trendzeist, web_search) under tools: in the use case"
                )
        web_get, list_feeds = ctx.tools["web_get"], ctx.tools["list_feeds"]

        def get(url: str) -> tuple[int, str]:
            try:
                got = json.loads(str(web_get.fn(web_get.args_model(url=url))))
            except Exception as exc:
                raise ToolError(f"{type(exc).__name__}: {exc}") from exc
            return int(got["status"]), str(got["body"])

        feeds = {
            str(k): str(v)
            for k, v in json.loads(str(list_feeds.fn(list_feeds.args_model()))).items()
        }
        tz_tool = ctx.tools.get("trendzeist")
        search_tool = ctx.tools.get("web_search")

        def trendzeist(tool: str, args: dict[str, Any]) -> str:
            assert tz_tool is not None
            try:
                return str(tz_tool.fn(tz_tool.args_model(tool=tool, args=args)))
            except Exception as exc:
                raise ToolError(str(exc)) from exc

        def trendzeist_cached(tool: str, args: dict[str, Any]) -> bool:
            assert tz_tool is not None
            try:
                return (
                    str(
                        tz_tool.fn(
                            tz_tool.args_model(tool=tool, args=args, cached_only=True)
                        )
                    )
                    == "1"
                )
            except Exception:
                return False

        def search(query: str) -> str | None:
            assert search_tool is not None
            try:
                return str(search_tool.fn(search_tool.args_model(query=query)))
            except Exception as exc:
                raise ToolError(str(exc)) from exc

        if ctx.model is None and s.use_model:
            ctx.note(
                "No model configured: topics are collected but their categories stay 'unknown'"
            )
        tables = collect(
            get=get,
            feeds=feeds,
            languages=s.languages,
            days=s.days,
            today=inputs.as_of_date,
            model=ctx.model if s.use_model else None,
            trendzeist=trendzeist if tz_tool is not None else None,
            trendzeist_cached=trendzeist_cached if tz_tool is not None else None,
            search=search if search_tool is not None else None,
            preselect=s.preselect,
            min_views=s.min_views,
            min_growth_pct=s.min_growth_pct,
            max_topics=s.max_topics,
            enrich_top=s.enrich_top,
            max_wait_s=s.max_wait_s,
            log=ctx.note,
        )
        for name, rows in tables.items():
            if rows:
                ctx.store.write(f"clean.{name}", rows)
        topic_name = {
            t["topic_id"]: t["canonical_name"] for t in tables["trend_topics"]
        }
        sources = {x["source_id"]: x for x in tables["trend_sources"]}
        unexplained = 0
        states = 0
        for e in tables["trend_events"]:
            ids = json.loads(e["evidence_source_ids"])
            if all(
                sources[i]["source_type"] == "wikipedia_pageviews"
                for i in ids
                if i in sources
            ):
                unexplained += 1
            if str(e["region_code"]).startswith("IN-"):
                states += 1
            ctx.decide(
                f"{topic_name.get(e['topic_id'], e['topic_id'])} ({e['language_code']})",
                f"{e['trend_status']} in {e['region_code']}",
                f"score {e['trend_score']}, confidence {e['confidence_score']}: {e['trend_reason']}",
            )
        summary = (
            f"{len(tables['trend_events'])} trends, {len(tables['trend_topics'])} topics; "
            f"{states} placed in a state, {unexplained} unexplained"
        )
        return ctx.result(
            CollectOutput(
                topics=tables["trend_topics"],
                sources=tables["trend_sources"],
                observations=tables["trend_observations"],
                events=tables["trend_events"],
                snapshots=tables["trend_snapshots"],
                weekly_history=tables["trend_weekly_history"],
                states_found=states,
                unexplained=unexplained,
                summary=summary,
            )
        )
