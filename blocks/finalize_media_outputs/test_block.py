from __future__ import annotations

import pytest

from contract.block import make_context

from .block import FinalizeMediaOutputs, Input


def _channels() -> list[dict[str, str]]:
    return [
        {"channel_id": "CH001", "decision": "go"},
        {"channel_id": "CH002", "decision": "no_go"},
    ]


def test_only_go_channels_keep_their_schedule() -> None:
    schedule = [
        {"channel_id": "CH001", "title_id": "T1"},
        {
            "channel_id": "CH002",
            "title_id": "T2",
        },  # a no_go channel must not export a schedule
    ]
    out = (
        FinalizeMediaOutputs()
        .run(Input(channels=_channels(), schedule=schedule), make_context())
        .output
    )
    assert [s["channel_id"] for s in out.schedule] == ["CH001"]
    assert len(out.channels) == 2  # every candidate is still reported
    assert out.summary == "1 GO channels; 1 final slots"


def test_a_go_channel_without_a_schedule_is_an_error() -> None:
    with pytest.raises(ValueError, match="GO channel missing"):
        FinalizeMediaOutputs().run(
            Input(channels=_channels(), schedule=[]), make_context()
        )


def test_orphan_rows_and_duplicate_channels_are_errors() -> None:
    with pytest.raises(ValueError, match="Orphan"):
        FinalizeMediaOutputs().run(
            Input(
                channels=_channels(),
                schedule=[{"channel_id": "CH009", "title_id": "T1"}],
            ),
            make_context(),
        )
    with pytest.raises(ValueError, match="Duplicate"):
        FinalizeMediaOutputs().run(
            Input(channels=_channels() + _channels()[:1], schedule=[]), make_context()
        )
