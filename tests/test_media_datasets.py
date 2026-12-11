"""Registering a dataset for the Media Studio: two requests for the same data at once must both succeed."""

from __future__ import annotations

import errno
import importlib
import json
import shutil
import uuid
from pathlib import Path

import pytest

from scout.build_out import build
from tests.helpers import make_input, rows, topic

datasets = importlib.import_module(
    "demo.media_api.datasets"
)  # untyped demo code: kept out of the type check
ROOT: Path = datasets.ROOT


def _built(base: Path, where: Path) -> Path:
    folder = make_input(base, where, [topic("T1", "Makkal Kaavalan")])
    events = rows(
        folder / "live" / "trend_events.csv"
    )  # the evidence check the Trends finder saves: every trend passed
    (folder / "live" / "check_report.json").write_text(
        json.dumps(
            {
                "collected_at": max(e["detected_at"] for e in events),
                "checked_at": "2026-12-10T10:00:00",
                "passed": len(events),
                "passed_event_ids": [e["event_id"] for e in events],
                "rejected": [],
            }
        ),
        encoding="utf-8",
    )
    build(folder)
    return folder


def test_a_second_registration_of_the_same_data_uses_the_first_snapshot(
    base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = ROOT / "data" / f"_test_{uuid.uuid4().hex[:8]}"
    shutil.copytree(
        _built(base, tmp_path / "in"), folder, ignore=shutil.ignore_patterns("live")
    )
    original = Path.rename

    def rename(self: Path, target: Path) -> Path:
        if (
            ".staging-" in self.name
        ):  # the other request finished first: macOS says "Directory not empty"
            shutil.copytree(self, target)
            raise OSError(errno.ENOTEMPTY, "Directory not empty")
        return original(self, target)

    monkeypatch.setattr(Path, "rename", rename)
    try:
        got = datasets.register(str(folder.relative_to(ROOT)), tmp_path)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    assert Path(got["path"]).is_dir()
    assert not list(
        (tmp_path / "datasets").glob("*.staging-*")
    )  # the losing request cleaned up its copy
