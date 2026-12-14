from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from contract.block import make_context
from fastlib import runtime as fast_blocks
from fastlib.runtime import FastIn

from .block import FastTimeSlots, Settings

RUN = "runs/fast/_test_time_slots"


@pytest.fixture
def workspace() -> Iterator[Path]:
    ws = fast_blocks.new_workspace(RUN)
    yield ws
    shutil.rmtree(ws, ignore_errors=True)


def test_the_settings_have_defaults_and_bounds() -> None:
    s = Settings()
    values = s.model_dump()
    assert values["channel_language"] == "ta" and values["dayparts"]
    with pytest.raises(ValueError):
        Settings(channel_language="xx")


def test_a_run_makes_time_slots_for_the_chosen_language_in_its_own_folder(
    workspace: Path,
) -> None:
    ctx = make_context(settings={"channel_language": "te"})
    result = FastTimeSlots().run(
        FastIn(workspace=str(workspace.relative_to(fast_blocks.ROOT))), ctx
    )
    assert result.output.channels == ["FC06", "FC07", "FC08", "FC09", "FC10"]
    assert (workspace / "out/FC06_time_slots_stage4.json").exists()
    # the choice is written into the run's own copy, never into the shared dataset
    assert '"te"' in (workspace / "in/schedule_settings.json").read_text()
    assert '"ta"' in (fast_blocks.DATA / "in/schedule_settings.json").read_text()


def test_a_workspace_outside_the_repository_folders_is_refused() -> None:
    with pytest.raises(ValueError):
        FastTimeSlots().run(FastIn(workspace="../../etc"), make_context())
