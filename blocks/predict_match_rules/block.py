"""predict_match_rules: the rule-based match between each event and the themes a channel holds.

Words shared between the event (its name, kind and note) and a theme (its name, description and story words) score the theme; the best
ones are kept, at most `predict_max_themes`. This is the fallback when the agent gives no usable answer, and a check on it.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict

from contract.block import Block, BlockContext, BlockResult
from fastlib.runtime import settings_for  # noqa: E402

MatchRulesSettings = settings_for({"predict"})

STOP = {"and", "the", "for", "new", "start"}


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


class MatchRulesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    events: list[ChannelEvents]
    themes: list[ChannelThemes]


class MatchRulesOutput(BaseModel):
    rule_picks: list[ChannelPicks]
    summary: str


def words(text: str, shortest: int) -> set[str]:
    return {
        w
        for w in re.findall(r"[a-z]+", text.lower())
        if w not in STOP and len(w) >= shortest
    }


class PredictMatchRules(Block[MatchRulesInput, MatchRulesOutput]):
    name = "predict_match_rules"
    input_model = MatchRulesInput
    output_model = MatchRulesOutput
    settings_model = MatchRulesSettings

    def run(
        self, inputs: MatchRulesInput, ctx: BlockContext
    ) -> BlockResult[MatchRulesOutput]:
        s = MatchRulesSettings.model_validate(ctx.settings)
        settings = s.model_dump()
        min_word_length = int(settings["predict_min_word_length"])
        max_themes = int(settings["predict_max_themes"])
        held = {c.channel_id: c.themes for c in inputs.themes}
        result, matched, total = [], 0, 0
        for ch in inputs.events:
            picks = []
            for e in ch.events:
                ev = words(f"{e.name} {e.kind} {e.suggested_note}", min_word_length)
                scored = sorted(
                    (
                        (
                            len(
                                ev
                                & words(
                                    f"{h.theme} {h.description} {h.story_words}",
                                    min_word_length,
                                )
                            ),
                            h.theme,
                        )
                        for h in held.get(ch.channel_id, [])
                    ),
                    key=lambda x: (-x[0], x[1]),
                )
                chosen = [t for n, t in scored[:max_themes] if n > 0]
                total += 1
                matched += bool(chosen)
                picks.append(
                    Pick(
                        event_id=e.event_id,
                        themes=chosen,
                        why="shares words with the event"
                        if chosen
                        else "no theme fits",
                    )
                )
            result.append(ChannelPicks(channel_id=ch.channel_id, picks=picks))
        summary = f"{matched} of {total} events matched by words"
        ctx.note(summary)
        return ctx.result(MatchRulesOutput(rule_picks=result, summary=summary))
