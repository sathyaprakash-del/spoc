"""trends_tag_records: a theme, a film and names for each record.

A model reads each record and gives it one or two short English theme keywords, the film or series it is about, and the people the text
names. A record seen before (same text, same trend) takes its answer from the saved answers of the collection, so a rerun asks the model
only about new records. The avoid list then drops theme words and whole records the user does not want.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from contract.block import Block, BlockContext, BlockResult

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scout.themes import Record, apply_avoid, apply_cache, classify, load_avoid  # noqa: E402


class Settings(BaseModel):
    use_cache: bool = Field(
        default=True,
        description="Take the saved answer for a record seen before (theme_cache.json in the collection's folder).",
    )
    use_agent: bool = Field(
        default=True,
        description="Ask the model about records with no saved answer. Off: only saved answers are used.",
    )
    avoid_file: str = Field(
        default="config/theme_avoid.json",
        description="Theme words and phrases to keep out (inside config/).",
    )


class TagRecordsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_dir: str
    records: list[Record]
    prompts: dict[str, str] = {}


class TagRecordsOutput(BaseModel):
    records: list[Record]
    summary: str


class TrendsTagRecords(Block[TagRecordsInput, TagRecordsOutput]):
    name = "trends_tag_records"
    input_model = TagRecordsInput
    output_model = TagRecordsOutput
    settings_model = Settings

    def run(
        self, inputs: TagRecordsInput, ctx: BlockContext
    ) -> BlockResult[TagRecordsOutput]:
        s = Settings.model_validate(ctx.settings)
        records = inputs.records
        cache: dict[str, Any] = {}
        path = (ROOT / inputs.source_dir / "theme_cache.json").resolve()
        if s.use_cache and path.is_file() and (ROOT / "data").resolve() in path.parents:
            cache = json.loads(path.read_text(encoding="utf-8"))
        before = len(cache)
        problem = ""
        if s.use_agent and ctx.model is not None:
            problem = classify(
                records,
                ctx.model,
                ctx.note,
                cache,
                inputs.prompts.get("trends_tag_agent"),
            )
        elif cache:
            apply_cache(records, cache)  # no model: the saved answers only
        else:
            ctx.note("no model and no saved answers: no record gets a theme")
        avoid = load_avoid(
            (ROOT / s.avoid_file).resolve()
            if (ROOT / "config").resolve() in (ROOT / s.avoid_file).resolve().parents
            else None
        )
        removed = apply_avoid(records, avoid)
        tagged = sum(1 for r in records if r.raw_themes)
        summary = (
            f"{tagged} of {len(records)} records got a theme ({before} saved answers, {len(cache) - before} new); "
            f"avoid list removed {sum(removed['records'].values())} records and {sum(removed['themes'].values())} theme words"
            + (f"; {problem}" if problem else "")
        )
        ctx.note(summary)
        return ctx.result(TagRecordsOutput(records=records, summary=summary))
