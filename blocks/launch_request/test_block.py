from __future__ import annotations

from pathlib import Path

from contract.block import make_context

from .block import LaunchRequest, LaunchRequestInput


def _inputs() -> LaunchRequestInput:
    base = {"territory": "IN", "theme": "90s sci-fi", "topic": "90s sci-fi", "title_ids": ["T1"], "revenue": 200.0, "cost": 100.0,
            "uplift": 2.0, "slot_hours": 30.0, "reason": "ok"}  # fmt: skip
    return LaunchRequestInput.model_validate(
        {
            "channels": [
                {"channel_id": "CH1", "decision": "go", **base},
                {"channel_id": "CH2", "decision": "no_go", **base},
            ],
            "schedule": [
                {
                    "channel_id": "CH1",
                    "start_ts": "2026-02-01T00:00",
                    "end_ts": "2026-02-01T02:12",
                    "title_id": "T1",
                }
            ],
        }
    )


def test_dry_run_plans_files_for_go_channels_only(tmp_path: Path) -> None:
    ctx = make_context(outbox_dir=tmp_path / "out", dry_run=True)
    result = LaunchRequest().run(_inputs(), ctx)
    assert result.output.launched == ["CH1"]
    assert not result.output.written and not (tmp_path / "out").exists()
    assert (
        len(result.record.writes) == 3
    )  # plan, schedule, request: recorded, not written


def test_live_run_writes_files(tmp_path: Path) -> None:
    ctx = make_context(outbox_dir=tmp_path / "out", dry_run=False)
    result = LaunchRequest().run(_inputs(), ctx)
    assert result.output.written
    assert (
        (tmp_path / "out" / "launch_CH1_schedule.csv")
        .read_text()
        .splitlines()[1]
        .startswith("CH1,2026-02-01T00:00")
    )
