"""The nine fast_* blocks chained with no model, on a throwaway copy of the dataset (the current data is not touched)."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from contract.block import make_context
from usecase.run import ROOT, load_block, load_usecase

RUN = "runs/fast/_test_pipeline"


@pytest.fixture
def run_dir() -> Iterator[str]:
    yield RUN
    shutil.rmtree(ROOT / RUN, ignore_errors=True)


def chain(usecase: str, settings: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Runs the blocks of a use case in order, each fed from the outputs before it, as the runner does. Returns the outputs by step id."""
    outputs: dict[str, BaseModel] = {}
    for step in load_usecase(ROOT / usecase).steps:
        assert step.block is not None, f"{step.id} must be a block step"
        block = load_block(ROOT / "blocks", step.block).block
        wanted = {
            key: outputs[value[1:].partition(".")[0]].model_dump()[
                value.partition(".")[2]
            ]
            for key, value in step.inputs.items()
        }
        result = block.run(
            type(block).input_model(**wanted),
            make_context(settings=settings.get(step.block, {})),
        )
        outputs[step.id] = result.output
    return outputs


def test_the_blocks_run_in_order_without_a_model_and_the_run_is_its_own_folder(
    run_dir: str,
) -> None:
    before = (ROOT / "data/out/out/FC01_schedule_stage6.csv").stat().st_mtime
    first = {"run_dir": run_dir, "use_agent": False}
    out = chain(
        "usecase/usecase.yaml",
        {
            "fast_filter_themes": first,
            "fast_schedule_week": {"use_agent": False},
            "fast_ad_plan": {"use_agent": False},
        },
    )
    assert (
        list(out)[:2] == ["prompts", "filter"]
        and "theme_filter_agent" in out["prompts"].prompts
    )
    last = out["ads"]
    folder = ROOT / last.workspace / "out"
    assert Path(last.workspace) == Path(run_dir)
    assert last.channels == ["FC01", "FC02", "FC03", "FC04", "FC05"]
    assert (folder / "FC01_schedule_stage6.csv").exists() and (
        folder / "FC01_ad_plan_stage7.csv"
    ).exists()
    assert not (folder / "FC03_schedule_stage6.csv").exists()  # too few titles: no week
    assert (ROOT / "data/out/out/FC01_schedule_stage6.csv").stat().st_mtime == before


def test_a_run_may_use_its_own_prompt_text_and_it_reaches_the_agent_block(
    run_dir: str,
) -> None:
    from contract.model import FakeModel

    block = load_block(ROOT / "blocks", "fast_filter_themes").block
    seen = FakeModel(['{"answers": []}'])
    ctx = make_context(settings={"run_dir": run_dir, "use_agent": True}, model=seen)
    block.run(
        type(block).input_model(
            prompts={"theme_filter_agent": "MY OWN INSTRUCTIONS {{categories}}"}
        ),
        ctx,
    )
    assert seen.seen and seen.seen[0][0].content.startswith(
        "MY OWN INSTRUCTIONS natural disaster"
    )


def test_a_changed_setting_reaches_its_own_run_only(run_dir: str) -> None:
    first = load_block(ROOT / "blocks", "fast_filter_themes").block
    result = first.run(
        type(first).input_model(),
        make_context(
            settings={
                "use_agent": False,
                "run_dir": run_dir,
                "channel_language": "ml",
                "event_lookahead_weeks": 20,
            }
        ),
    )
    assert result.output.channels == ["FC11", "FC12", "FC13", "FC14", "FC15"]
    own = (ROOT / run_dir / "in/schedule_settings.json").read_text()
    shared = (ROOT / "data/out/in/schedule_settings.json").read_text()
    assert '"event_lookahead_weeks": 20' in own and '"channel_language": "ml"' in own
    assert (
        '"event_lookahead_weeks": 12' in shared and '"channel_language": "ta"' in shared
    )
