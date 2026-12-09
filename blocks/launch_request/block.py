"""launch_request: write the launch plan, schedule and request to the outbox.

Only channels with decision `go` are included. The block needs the programming head's
approval (the use case puts an approval step before it); in a dry run it only records the
files it would write.
"""

from __future__ import annotations

from pydantic import BaseModel

from contract.block import Block, BlockContext, BlockResult


class ChannelIn(BaseModel):
    channel_id: str
    territory: str
    theme: str
    topic: str
    title_ids: list[str]
    decision: str
    revenue: float
    cost: float
    uplift: float
    slot_hours: float
    reason: str


class SlotIn(BaseModel):
    channel_id: str
    start_ts: str
    end_ts: str
    title_id: str


class LaunchRequestInput(BaseModel):
    channels: list[ChannelIn]
    schedule: list[SlotIn]


class LaunchRequestOutput(BaseModel):
    launched: list[str]
    files: list[str]
    written: bool
    summary: str


class LaunchRequestSettings(BaseModel):
    prefix: str = "launch"


class LaunchRequest(Block[LaunchRequestInput, LaunchRequestOutput]):
    name = "launch_request"
    input_model = LaunchRequestInput
    output_model = LaunchRequestOutput
    settings_model = LaunchRequestSettings

    def run(
        self, inputs: LaunchRequestInput, ctx: BlockContext
    ) -> BlockResult[LaunchRequestOutput]:
        settings = LaunchRequestSettings.model_validate(ctx.settings)
        go = [c for c in inputs.channels if c.decision == "go"]
        files: list[str] = []
        written = False

        def send(name: str, text: str) -> None:
            nonlocal written
            files.append(name)
            if ctx.outbox is None:
                return
            path = ctx.outbox.write(name, text)
            written = written or path is not None

        for c in go:
            send(
                f"{settings.prefix}_{c.channel_id}_plan.md",
                "\n".join(
                    [
                        f"# Channel plan {c.channel_id}: {c.theme}",
                        "",
                        f"- Territory: {c.territory}",
                        f"- Trend uplift: {c.uplift:.2f}",
                        f"- Titles: {len(c.title_ids)}, {c.slot_hours:.1f} hours of slots per cycle",
                        f"- Forecast: revenue {c.revenue:,.2f} against cost {c.cost:,.2f} USD per week",
                        f"- Why: {c.reason}",
                        "",
                        "Titles: " + ", ".join(c.title_ids),
                        "",
                    ]
                ),
            )
            rows = ["channel_id,start_ts,end_ts,title_id"] + [
                f"{s.channel_id},{s.start_ts},{s.end_ts},{s.title_id}"
                for s in inputs.schedule
                if s.channel_id == c.channel_id
            ]
            send(
                f"{settings.prefix}_{c.channel_id}_schedule.csv", "\n".join(rows) + "\n"
            )
        request = ["# Launch request", "", "For approval by the programming head.", ""]
        request += [
            f"- {c.channel_id} {c.theme} ({c.territory}): revenue {c.revenue:,.0f}, cost {c.cost:,.0f}"
            for c in go
        ] or ["No channel is ready to launch."]
        send(f"{settings.prefix}_request.md", "\n".join(request) + "\n")
        summary = f"{len(go)} channels in the launch request; {len(files)} files {'written' if written else 'planned (dry run)'}"
        ctx.note(summary)
        for c in go:
            ctx.decide(c.channel_id, "launch requested", c.reason)
        return ctx.result(
            LaunchRequestOutput(
                launched=[c.channel_id for c in go],
                files=files,
                written=written,
                summary=summary,
            )
        )
