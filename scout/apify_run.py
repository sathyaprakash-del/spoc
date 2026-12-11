"""Run an Apify actor through the Apify MCP server and read its rows.

An actor tool answers at once with a run id; the rows exist when the run has finished. So a call is three MCP calls:
the actor tool (starts the run), get-actor-run (waits, 30 s at a time) and get-dataset-items (reads the rows). The
spend guard counts the run, not the polling. Nothing here is specific to one actor.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from scout.mcp import McpError

Call = Callable[[str, str, dict[str, Any]], str]
WAIT_S = 30
MAX_WAIT_S = 240


def _json(text: str) -> dict[str, Any]:
    start = text.find("{")
    try:
        value = json.loads(text[start:]) if start >= 0 else {}
    except ValueError:
        decoder = json.JSONDecoder()
        value, _ = decoder.raw_decode(text[start:])
    return value if isinstance(value, dict) else {}


def run_actor(
    call: Call,
    tool: str,
    args: dict[str, Any],
    limit: int = 100,
    dataset: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Start the actor tool, wait for the run to end, and return its dataset rows (at most `limit`). `dataset` adds
    options to the read (fields, omit ...), so a large row is cut to what is needed."""
    started = _json(call("apify", tool, args))
    run_id = str(started.get("runId", ""))
    if not run_id:
        raise McpError(f"{tool} did not start a run: {str(started)[:160]}")
    status = str(started.get("status", ""))
    info = started
    waited = 0
    while status in ("READY", "RUNNING") and waited < MAX_WAIT_S:
        info = _json(
            call("apify", "get-actor-run", {"runId": run_id, "waitSecs": WAIT_S})
        )
        status = str(info.get("status", ""))
        waited += WAIT_S
        if status in ("READY", "RUNNING"):
            time.sleep(1)
    if status != "SUCCEEDED":
        raise McpError(f"{tool} run {run_id} ended as {status or 'unknown'}")
    dataset_id = (
        ((info.get("storages") or {}).get("datasets") or {})
        .get("default", {})
        .get("id", "")
    )
    if not dataset_id:
        return []
    text = call(
        "apify",
        "get-dataset-items",
        {"datasetId": dataset_id, "limit": limit, **(dataset or {})},
    )
    data = _json(text) if text.lstrip().startswith("{") else {}
    items = data.get("items") if isinstance(data.get("items"), list) else None
    if items is None:
        try:
            parsed = json.loads(text)
            items = parsed if isinstance(parsed, list) else parsed.get("items", [])
        except ValueError:
            items = []
    return [i for i in items if isinstance(i, dict)]
