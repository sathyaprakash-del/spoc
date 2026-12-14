from __future__ import annotations

import pytest

from contract.block import make_context
from usecase.run import ROOT

from .block import LoadTrendingInput, LoadTrendingOutput, TrendsLoadTrending

pytestmark = pytest.mark.skipif(
    not (ROOT / "data/out/live").is_dir(),
    reason="needs the saved collection in data/out/live",
)


def run(
    settings: dict[str, object] | None = None, regions: list[str] | None = None
) -> LoadTrendingOutput:
    inputs = LoadTrendingInput(source_dir="data/out/live", regions=regions or ["IN-TN"])
    return (
        TrendsLoadTrending().run(inputs, make_context(settings=settings or {})).output
    )


def test_the_rows_of_the_chosen_region_are_loaded() -> None:
    assert run().snapshots


def test_a_source_that_is_switched_off_adds_nothing_and_a_bad_folder_is_refused() -> (
    None
):
    assert run({"enabled": False}).snapshots == []
    with pytest.raises(ValueError):
        TrendsLoadTrending().run(
            LoadTrendingInput(source_dir="fast", regions=["IN-TN"]), make_context()
        )
