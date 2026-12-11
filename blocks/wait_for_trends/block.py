"""wait_for_trends: the first step of the Archive to FAST channel pipeline.

The channel pipeline builds themes from the trend files the Trends finder writes. If the Trends finder is still running
(collecting, checking or building), this step waits for it, then lets the run go on. It does not decide whether the
trends are good: the next step (check_trend_run) does that.

It reads the Trends finder's state through the `trend_status` tool (the runner builds it) and does nothing else.
After the wait it makes sure the data in this run is the data of the trend run that finished: if a newer trend run
finished after the data was taken, the run stops and says so, because its trend files are out of date.
"""

from __future__ import annotations

import json
import time
from typing import Any

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult


class WaitForTrendsError(RuntimeError):
    """The Trends finder did not finish in time, failed, or finished a newer run than this run's data."""


class WaitForTrendsInput(BaseModel):
    """No inputs: it reads the Trends finder's state."""


class WaitForTrendsOutput(BaseModel):
    state: str
    waited_s: float
    trend_run: str
    summary: str


class WaitForTrendsSettings(BaseModel):
    timeout_s: float = Field(default=900, ge=0, le=7200)
    poll_s: float = Field(default=2, gt=0, le=60)


class WaitForTrends(Block[WaitForTrendsInput, WaitForTrendsOutput]):
    name = "wait_for_trends"
    input_model = WaitForTrendsInput
    output_model = WaitForTrendsOutput
    settings_model = WaitForTrendsSettings

    def run(
        self, inputs: WaitForTrendsInput, ctx: BlockContext
    ) -> BlockResult[WaitForTrendsOutput]:
        settings = WaitForTrendsSettings.model_validate(ctx.settings)
        tool = ctx.tools.get("trend_status")
        if tool is None:
            raise ValueError(
                "wait_for_trends needs the trend_status tool: list it under tools: in the use case"
            )

        def status() -> dict[str, Any]:
            return dict(json.loads(str(tool.fn(tool.args_model()))))

        started = time.monotonic()
        now = status()
        announced = False
        while now.get("state") == "running":
            if not announced:
                ctx.note(
                    f"the Trends finder is running ({now.get('stage') or 'working'}): waiting for it to finish"
                )
                announced = True
            if time.monotonic() - started >= settings.timeout_s:
                raise WaitForTrendsError(
                    f"the Trends finder was still running after {settings.timeout_s:.0f} s ({now.get('stage') or 'working'})"
                )
            time.sleep(settings.poll_s)
            now = status()
        waited = round(time.monotonic() - started, 1)
        state = str(now.get("state") or "")
        if state == "failed":
            raise WaitForTrendsError(
                "the last Trends finder run failed: fix it and run it again before the channels are built"
            )
        if state == "":
            summary = "no Trends finder run has been recorded: nothing to wait for"
            ctx.decide("trends", "go on", summary)
            ctx.note(summary)
            return ctx.result(
                WaitForTrendsOutput(
                    state="none", waited_s=waited, trend_run="", summary=summary
                )
            )
        finished = str(now.get("run_id") or "")
        mine: str = ""
        if "raw.trend_run" in ctx.store.tables():
            rows = ctx.store.query(
                "SELECT run_id FROM raw.trend_run ORDER BY built_at DESC"
            )
            mine = str(rows[0]["run_id"]) if rows else ""
        if finished and mine and finished != mine:
            raise WaitForTrendsError(
                f"trend run {finished} finished after the data of this run was taken (trend run {mine}): start the run again"
            )
        summary = (
            f"the Trends finder is {state}"
            + (f" (trend run {finished})" if finished else "")
            + (f"; waited {waited} s" if waited >= 0.1 else "")
        )
        ctx.decide("trends", "go on", summary)
        ctx.note(summary)
        return ctx.result(
            WaitForTrendsOutput(
                state=state, waited_s=waited, trend_run=finished, summary=summary
            )
        )
