"""Build the tools a use case lists under `tools:` (the runner's job, never a block's).

The web tools sit behind scout.web.SafeWeb: allow-listed domains, request caps, a cache. The
transport is the MCP fetch server by default; SPOC_WEB_BACKEND=urllib uses plain HTTPS instead.
Nothing starts until a tool is first called.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from contract.agent import Tool
from scout.mcp import McpClient, McpConfig
from scout.spend import ApifyGuard
from scout.tools import TOOL_NAMES, build_tools
from scout.web import Policy, SafeWeb, make_backend

# The Trends finder writes its state here as it runs (demo/api/trends.py); SPOC_TRENDS_STATUS moves it (tests do).
TRENDS_STATUS = (
    Path(__file__).resolve().parents[1] / "data" / "out" / "live" / "trends_status.json"
)
EXTRA_TOOLS = ("trend_status",)


class _NoArgs(BaseModel):
    pass


def trend_status_tool() -> Tool:
    """What the Trends finder is doing now: {"state": "idle|running|done|failed", "run": n, "run_id": ..., "stage": ...}.
    An empty state means no Trends finder run has ever written one."""

    def read(_args: object) -> str:
        path = Path(os.environ.get("SPOC_TRENDS_STATUS") or TRENDS_STATUS)
        try:
            return json.dumps(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return json.dumps({"state": ""})

    return Tool(
        name="trend_status",
        description="the state of the Trends finder: idle, running, done or failed",
        args_model=_NoArgs,
        fn=read,
    )


def build_toolbox(
    names: list[str],
    *,
    cache_dir: Path,
    today: date | None = None,
    refresh: bool = False,
) -> tuple[dict[str, Tool], Callable[[], None]]:
    """The named tools, and a function that closes whatever they started."""
    if not names:
        return {}, lambda: None
    unknown = [n for n in names if n not in TOOL_NAMES and n not in EXTRA_TOOLS]
    if unknown:
        raise ValueError(
            f"unknown tools {unknown}; available: {[*TOOL_NAMES, *EXTRA_TOOLS]}"
        )
    extra = {n: trend_status_tool() for n in names if n in EXTRA_TOOLS}
    names = [n for n in names if n in TOOL_NAMES]
    if not names:
        return extra, lambda: None
    heavy = any(n in names for n in ("web_get", "trendzeist", "web_search"))
    web = SafeWeb(
        make_backend(os.environ.get("SPOC_WEB_BACKEND", "mcp")),
        Policy.load(trend_job=heavy),
        cache_dir,
        refresh=refresh,
    )
    mcp: McpClient | None = None
    guard: ApifyGuard | None = None
    if "trendzeist" in names or "web_search" in names:
        mcp = McpClient(McpConfig.load(), cache_dir, refresh=refresh)
    if "web_search" in names and os.environ.get("APIFY_TOKEN"):
        guard = ApifyGuard(
            os.environ["APIFY_TOKEN"],
            max_usd=float(os.environ.get("SCOUT_APIFY_USD", "0.50")),
            max_calls=int(os.environ.get("SCOUT_APIFY_CALLS", "5")),
        )
        guard.start()
    tools = build_tools(web, today=today, mcp=mcp, guard=guard)

    def close() -> None:
        web.close()
        if mcp is not None:
            mcp.close()

    return {**{n: tools[n] for n in names}, **extra}, close
