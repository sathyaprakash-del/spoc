"""Export all candidates and only independently validated GO schedules."""

from typing import Any

from pydantic import BaseModel

from contract.block import Block, BlockContext, BlockResult


class Input(BaseModel):
    channels: list[dict[str, Any]]
    schedule: list[dict[str, Any]]


class Output(BaseModel):
    channels: list[dict[str, Any]]
    schedule: list[dict[str, Any]]
    summary: str


class FinalizeMediaOutputs(Block[Input, Output]):
    name = "finalize_media_outputs"
    input_model = Input
    output_model = Output

    def run(self, inputs: Input, ctx: BlockContext) -> BlockResult[Output]:
        ids = {c["channel_id"] for c in inputs.channels}
        if len(ids) != len(inputs.channels):
            raise ValueError("Duplicate channel IDs")
        go = {c["channel_id"] for c in inputs.channels if c["decision"] == "go"}
        if any(s["channel_id"] not in ids for s in inputs.schedule):
            raise ValueError("Orphan schedule row")
        schedule = [s for s in inputs.schedule if s["channel_id"] in go]
        if {s["channel_id"] for s in schedule} != go:
            raise ValueError("GO channel missing validated schedule")
        return ctx.result(
            Output(
                channels=inputs.channels,
                schedule=schedule,
                summary=f"{len(go)} GO channels; {len(schedule)} final slots",
            )
        )
