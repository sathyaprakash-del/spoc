"""predict_decide: the final suggestion for each event of each channel.

The agent's answer is used where it passed the checks; otherwise the rule-based match; an event with neither gets no theme.
Each row says which one decided, so a reader can see how much came from the agent.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict

from contract.block import Block, BlockContext, BlockResult
from fastlib.runtime import settings_for  # noqa: E402

Settings = settings_for({"predict"})


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str
    date: str
    name: str
    kind: str
    language: str
    state: str
    suggested_note: str


class ChannelEvents(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    events: list[Event]


class Held(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: str
    description: str
    story_words: str
    hours: float
    planned: bool


class ChannelThemes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    themes: list[Held]


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str
    themes: list[str]
    why: str


class ChannelPicks(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    picks: list[Pick]


class Row(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str
    event: str
    kind: str
    date: str
    days_ahead: str
    launch_week: str
    theme: str
    in_plan: str
    hours_held: str
    source: str
    why: str


class ChannelRows(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    rows: list[Row]


class DecideInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    first_day: str
    events: list[ChannelEvents]
    themes: list[ChannelThemes]
    rule_picks: list[ChannelPicks]
    agent_picks: list[ChannelPicks]


class DecideOutput(BaseModel):
    rows: list[ChannelRows]
    summary: str


class PredictDecide(Block[DecideInput, DecideOutput]):
    name = "predict_decide"
    input_model = DecideInput
    output_model = DecideOutput
    settings_model = Settings

    def run(self, inputs: DecideInput, ctx: BlockContext) -> BlockResult[DecideOutput]:
        s = Settings.model_validate(ctx.settings)
        max_themes = int(s.model_dump()["predict_max_themes"])
        first = date.fromisoformat(inputs.first_day)
        held = {c.channel_id: {h.theme: h for h in c.themes} for c in inputs.themes}
        rules = {
            c.channel_id: {p.event_id: p for p in c.picks} for c in inputs.rule_picks
        }
        agent = {
            c.channel_id: {p.event_id: p for p in c.picks} for c in inputs.agent_picks
        }
        result, by = [], {"agent": 0, "rule": 0, "none": 0}
        for ch in inputs.events:
            rows = []
            for e in sorted(ch.events, key=lambda e: e.date):
                a, r = (
                    agent.get(ch.channel_id, {}).get(e.event_id),
                    rules.get(ch.channel_id, {}).get(e.event_id),
                )
                chosen, source = (
                    (a, "agent")
                    if a and a.themes
                    else (r, "rule")
                    if r and r.themes
                    else (None, "none")
                )
                by[source] += 1
                d = date.fromisoformat(e.date)
                for t in (chosen.themes[:max_themes] if chosen else []) or [""]:
                    h = held.get(ch.channel_id, {}).get(t)
                    rows.append(
                        Row(
                            event_id=e.event_id, event=e.name, kind=e.kind, date=e.date, days_ahead=str((d - first).days),
                            launch_week=str((d - first).days // 7 + 1), theme=t, in_plan=("yes" if h and h.planned else "no") if t else "",
                            hours_held=f"{h.hours:.1f}" if h else "", source=source, why=chosen.why if chosen else "no theme fits",
                        )
                    )  # fmt: skip
            result.append(ChannelRows(channel_id=ch.channel_id, rows=rows))
        summary = f"decided by the agent {by['agent']}, by the rules {by['rule']}, no theme {by['none']}"
        for cid, channel_themes in held.items():
            for row in next((c.rows for c in result if c.channel_id == cid), []):
                if row.theme and row.theme not in channel_themes:
                    raise ValueError(
                        f"{cid}: {row.theme!r} is not a theme the channel holds"
                    )
        ctx.note(summary)
        return ctx.result(DecideOutput(rows=result, summary=summary))
