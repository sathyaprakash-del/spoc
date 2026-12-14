from __future__ import annotations

import pytest

from contract.block import make_context
from usecase.run import ROOT

from .block import LoadSearchesInput, LoadSearchesOutput, TrendsLoadSearches

pytestmark = pytest.mark.skipif(
    not (ROOT / "data/out/live").is_dir(),
    reason="needs the saved collection in data/out/live",
)


def run(
    settings: dict[str, object] | None = None, regions: list[str] | None = None
) -> LoadSearchesOutput:
    inputs = LoadSearchesInput(source_dir="data/out/live", regions=regions or ["IN-TN"])
    return (
        TrendsLoadSearches().run(inputs, make_context(settings=settings or {})).output
    )


def test_the_rows_of_the_chosen_region_are_loaded() -> None:
    assert run().interest


def test_a_source_that_is_switched_off_adds_nothing_and_a_bad_folder_is_refused() -> (
    None
):
    assert run({"enabled": False}).interest == []
    with pytest.raises(ValueError):
        TrendsLoadSearches().run(
            LoadSearchesInput(source_dir="fast", regions=["IN-TN"]), make_context()
        )
