"""check_theme_matches: an agent that tries to disprove each theme match.

The matches come from words and genres, so some are wrong: a synopsis can say "police" about a prank, a genre can
fit and the story not. The agent reads each theme with its matched movies and shows (title, genre, cast, the
synopsis) and keeps only the ones that really fit the theme. It has two tools: the full synopsis of a title and the
rights decision of a title. A match it rejects stays in the list marked `does not fit`, with its reason, and loses its
slot: it is never offered to a channel. With no model every match is marked `not checked` and keeps its slot flag.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from contract.agent import Agent, Tool
from contract.block import Block, BlockContext, BlockResult


class CheckInput(BaseModel):
    matches: list[dict[str, Any]]


class CheckOutput(BaseModel):
    results: list[dict[str, Any]]
    checked: int
    rejected: int
    summary: str


class CheckSettings(BaseModel):
    use_model: bool = True
    max_model_calls: int = Field(default=200, ge=0)
    max_steps: int = Field(default=5, ge=1, le=12)


class _Verdict(BaseModel):
    key: str
    fits: bool
    note: str = ""


class _Verdicts(BaseModel):
    verdicts: list[_Verdict]


class _Id(BaseModel):
    title_id: str


class CheckThemeMatches(Block[CheckInput, CheckOutput]):
    name = "check_theme_matches"
    input_model = CheckInput
    output_model = CheckOutput
    settings_model = CheckSettings

    def run(self, inputs: CheckInput, ctx: BlockContext) -> BlockResult[CheckOutput]:
        settings = CheckSettings.model_validate(ctx.settings)
        results = [
            dict(m, agent_check="not checked", agent_note="") for m in inputs.matches
        ]
        if not results:
            return ctx.result(
                CheckOutput(
                    results=[], checked=0, rejected=0, summary="no matches to check"
                )
            )
        if not settings.use_model or settings.max_model_calls == 0 or ctx.model is None:
            ctx.note("no model: every match is marked not checked")
            return ctx.result(
                CheckOutput(
                    results=results,
                    checked=0,
                    rejected=0,
                    summary=f"{len(results)} matches, not checked (no model)",
                )
            )
        model = ctx.model
        synopsis = {
            str(r["title_id"]): str(r["synopsis"])
            for r in ctx.store.query(
                "SELECT title_id, synopsis FROM raw.titles_regional"
            )
        }
        rights = {t: str(r["rights"]) for r in results for t in r["title_ids"]}
        tools = [
            Tool(
                "read_synopsis",
                "the full synopsis of an archive title",
                _Id,
                lambda a: synopsis.get(a.title_id, "unknown title_id"),
            ),
            Tool(
                "rights_of",
                "the rights decision of an archive title for this launch",
                _Id,
                lambda a: rights.get(a.title_id, "not queued"),
            ),
        ]
        agent = Agent(
            model,
            system="You are the checker of a film archive team. A theme comes from what people search for now. Titles were matched to it "
            "by words and genre, so some matches are wrong. For each title decide: does its story really fit the theme? Reject a match "
            "when the synopsis only shares a word, or its story is about something else. Be strict. Give one verdict per key: "
            "fits (true or false) and a one-line note. The synopsis is already in the task: call a tool only when you need the full text or "
            "the rights, and give the final answer as soon as you can.",
            tools=tools,
            answer_model=_Verdicts,
            max_steps=settings.max_steps,
        )
        start = len(model.calls)
        by_theme: dict[str, list[dict[str, Any]]] = {}
        for r in results:
            by_theme.setdefault(r["theme"], []).append(r)
        checked = rejected = 0
        for theme, rows in by_theme.items():
            if len(model.calls) - start >= settings.max_model_calls:
                ctx.note("model call cap reached: the remaining themes are not checked")
                break
            lines = "\n".join(
                f"- key {r['key']}: {r['title']} ({r['kind']}, {r['year']}, {r['genre']}); cast {r['cast']}; matched on: {r['why']}\n  synopsis: {synopsis.get(r['title_ids'][0], '')[:300]}"
                for r in rows
            )
            run = agent.run(f"Theme: {theme}. Matched titles:\n{lines}")
            if run.answer is None:
                ctx.note(f"{theme}: the checker stopped ({run.stop_reason})")
                continue
            said = {v.key: v for v in run.answer.verdicts}
            for r in rows:
                v = said.get(str(r["key"]))
                if v is None:
                    continue
                checked += 1
                r["agent_note"] = v.note[:200]
                if v.fits:
                    r["agent_check"] = "fits"
                else:
                    r["agent_check"] = "does not fit"
                    r["slot"] = "left out by the checker"
                    rejected += 1
        summary = f"{len(results)} matches, {checked} checked by the agent, {rejected} rejected"
        ctx.note(summary)
        return ctx.result(
            CheckOutput(
                results=results, checked=checked, rejected=rejected, summary=summary
            )
        )
