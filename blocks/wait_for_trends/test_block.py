from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import BaseModel

from contract.agent import Tool
from contract.block import make_context
from contract.store import Store

from .block import WaitForTrends, WaitForTrendsError, WaitForTrendsInput


class _NoArgs(BaseModel):
    pass


def _tool(states: list[dict[str, Any]]) -> tuple[Tool, list[int]]:
    """A trend_status tool that answers with each state in turn, and the last one for ever."""
    calls = [0]

    def read(_args: object) -> str:
        got = states[min(calls[0], len(states) - 1)]
        calls[0] += 1
        return json.dumps(got)

    return Tool(name="trend_status", description="", args_model=_NoArgs, fn=read), calls


def _run(states: list[dict[str, Any]], run_id: str = "R1", **settings: object) -> Any:
    store = Store()
    if run_id:
        store.load_rows(
            "raw.trend_run", [{"run_id": run_id, "built_at": "2026-12-10T10:00:00"}]
        )
    tool, _ = _tool(states)
    ctx = make_context(store=store, settings={"poll_s": 0.01, **settings})
    ctx.tools["trend_status"] = tool
    return WaitForTrends().run(WaitForTrendsInput(), ctx).output


def test_it_waits_while_the_trends_finder_runs_and_goes_on_when_it_is_done() -> None:
    out = _run(
        [
            {"state": "running", "stage": "checking"},
            {"state": "running"},
            {"state": "done", "run_id": "R1"},
        ]
    )
    assert out.state == "done" and out.trend_run == "R1"


def test_a_failed_trends_finder_stops_the_run() -> None:
    with pytest.raises(WaitForTrendsError, match="failed"):
        _run([{"state": "running"}, {"state": "failed"}])


def test_it_gives_up_after_the_timeout() -> None:
    with pytest.raises(WaitForTrendsError, match="still running"):
        _run([{"state": "running", "stage": "collecting"}], timeout_s=0.05)


def test_a_newer_trend_run_than_this_runs_data_stops_the_run() -> None:
    with pytest.raises(WaitForTrendsError, match="start the run again"):
        _run([{"state": "done", "run_id": "R2"}], run_id="R1")


def test_no_record_means_nothing_to_wait_for() -> None:
    assert _run([{"state": ""}], run_id="").state == "none"


def test_without_the_tool_it_says_how_to_add_it() -> None:
    with pytest.raises(ValueError, match="trend_status"):
        WaitForTrends().run(WaitForTrendsInput(), make_context(store=Store()))


def test_it_does_not_sleep_when_nothing_is_running(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slept: list[float] = []
    sleep: Callable[[float], None] = slept.append
    monkeypatch.setattr("time.sleep", sleep)
    _run([{"state": "done", "run_id": "R1"}])
    assert slept == []
