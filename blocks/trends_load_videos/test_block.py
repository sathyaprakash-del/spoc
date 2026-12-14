from __future__ import annotations

import pytest

from contract.block import make_context
from usecase.run import ROOT

from .block import LoadVideosInput, LoadVideosOutput, TrendsLoadVideos

pytestmark = pytest.mark.skipif(
    not (ROOT / "data/out/live").is_dir(),
    reason="needs the saved collection in data/out/live",
)


def run(
    settings: dict[str, object] | None = None, regions: list[str] | None = None
) -> LoadVideosOutput:
    inputs = LoadVideosInput(source_dir="data/out/live", regions=regions or ["IN-TN"])
    return TrendsLoadVideos().run(inputs, make_context(settings=settings or {})).output


def test_the_rows_of_the_chosen_region_are_loaded() -> None:
    assert run().videos


def test_a_source_that_is_switched_off_adds_nothing_and_a_bad_folder_is_refused() -> (
    None
):
    assert run({"enabled": False}).videos == []
    with pytest.raises(ValueError):
        TrendsLoadVideos().run(
            LoadVideosInput(source_dir="fast", regions=["IN-TN"]), make_context()
        )
