from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from demo.api import trends
from demo.api.server import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _status_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A test run publishes its state to a temporary file, never to the real data/out/live."""
    monkeypatch.setenv("SPOC_TRENDS_STATUS", str(tmp_path / "trends_status.json"))


def test_the_pipeline_lists_seven_steps_with_numbers_from_the_files() -> None:
    body = client.get("/api/trends/pipeline").json()
    assert [s["id"] for s in body["steps"]] == ["discover", "explain", "place", "label", "interest", "search", "themes", "theme_check", "check", "build", "handoff"]  # fmt: skip
    assert all("stats" in s and "what" in s for s in body["steps"])


def test_a_step_returns_its_rows_and_an_unknown_step_is_404() -> None:
    got = client.get("/api/trends/step/label").json()
    assert got["columns"][0] == "topic" and len(got["rows"]) <= 40
    assert client.get("/api/trends/step/nope").status_code == 404


def test_the_check_step_runs_the_real_block() -> None:
    got = client.get("/api/trends/step/check").json()
    assert {s["label"] for s in got["stats"]} in (
        set(),
        {"Passed", "Rejected", "Warnings"},
    )


def test_only_one_run_at_a_time(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    release = threading.Event()
    seen: list[list[str]] = []

    def fake(cmd: list[str]) -> int:  # never touch the real data from a test
        seen.append(cmd)
        release.wait(5)
        return 0

    monkeypatch.setattr(
        trends, "HISTORY", tmp_path / "history.jsonl"
    )  # a test run is not a real run
    monkeypatch.setattr(trends, "_stream", fake)
    monkeypatch.setattr(
        trends,
        "run_check",
        lambda *a, **k: {"summary": "ok", "passed": 1, "rejected": [], "warnings": []},
    )
    assert client.post("/api/trends/run", json={"mode": "rebuild"}).status_code == 200
    assert client.post("/api/trends/run", json={"mode": "rebuild"}).status_code == 409
    release.set()
    for _ in range(50):
        if client.get("/api/trends/job").json()["state"] != "running":
            break
        time.sleep(0.1)
    assert client.get("/api/trends/job").json()["state"] == "done"
    assert any("scout.build_out" in cmd for cmd in seen) and any(
        "scout.interest" in cmd for cmd in seen
    )


def test_the_setup_comes_from_the_real_config_files() -> None:
    got = client.get("/api/trends/config").json()
    assert {m["name"] for m in got["mcp"]} == {"trendzeist", "apify"}
    assert (
        got["rules"]["stateThreshold"] == 0.7 and got["limits"]["apifyUsdPerRun"] == 0.5
    )
    assert all("path" in f for f in got["inputs"] + got["outputs"])
    assert "token" not in str(got).lower()


def test_the_report_is_made_from_the_live_files_not_samples() -> None:
    got = client.get("/api/trends/report").json()
    if not got["ready"]:
        return
    assert [c["id"] for c in got["cards"]] == [
        "found",
        "reason",
        "state",
        "check",
        "built",
        "top",
        "hottest",
    ]
    assert (
        len(got["trend"]["labels"]) == 12 and len(got["trend"]["series"]["all"]) == 12
    )
    assert got["top"] == sorted(got["top"], key=lambda t: -t["score"])
    assert not any(r["label"].startswith("territory ") for r in got["byState"])


def _run_to_the_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, **body: object
) -> dict[str, Any]:
    monkeypatch.setattr(trends, "HISTORY", tmp_path / "history.jsonl")
    monkeypatch.setattr(trends, "_stream", lambda cmd: 0)
    monkeypatch.setattr(
        trends,
        "run_check",
        lambda *a, **k: {"summary": "ok", "passed": 1, "rejected": [], "warnings": []},
    )
    assert (
        client.post("/api/trends/run", json={"mode": "rebuild", **body}).status_code
        == 200
    )
    for _ in range(100):
        got: dict[str, Any] = client.get("/api/trends/job").json()
        if got["state"] != "running":
            return got
        time.sleep(0.1)
    raise AssertionError("the run did not end")


def test_a_successful_run_starts_the_archive_run_for_the_owner(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    started: list[tuple[str, str]] = []

    def fake(owner: str, trend_run: str) -> dict[str, object]:
        started.append((owner, trend_run))
        return {
            "state": "started",
            "job_id": "J1",
            "spec_id": "S",
            "dataset_id": "D",
            "error": "",
        }

    monkeypatch.setattr(trends, "start_archive", fake)
    got = _run_to_the_end(monkeypatch, tmp_path, archive=True, owner="a@b.co")
    assert got["state"] == "done" and got["archive"]["job_id"] == "J1"
    assert started and started[0][0] == "a@b.co"


def test_the_archive_run_does_not_start_unless_asked_and_a_failure_to_start_does_not_fail_the_trend_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def boom(owner: str, trend_run: str) -> dict[str, object]:
        raise RuntimeError("the Media API is not reachable")

    monkeypatch.setattr(trends, "start_archive", boom)
    assert _run_to_the_end(monkeypatch, tmp_path, archive=False)["archive"] is None
    got = _run_to_the_end(monkeypatch, tmp_path, archive=True, owner="a@b.co")
    assert (
        got["state"] == "done"
        and got["archive"]["state"] == "failed"
        and "not reachable" in got["archive"]["error"]
    )


def test_a_failed_trend_run_never_starts_the_archive_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    called: list[str] = []

    def record(owner: str, run: str) -> dict[str, object]:
        called.append(owner)
        return {}

    monkeypatch.setattr(trends, "start_archive", record)
    monkeypatch.setattr(trends, "HISTORY", tmp_path / "history.jsonl")
    monkeypatch.setattr(trends, "_stream", lambda cmd: 1)  # the build fails
    monkeypatch.setattr(
        trends,
        "run_check",
        lambda *a, **k: {"summary": "ok", "passed": 1, "rejected": [], "warnings": []},
    )
    client.post(
        "/api/trends/run", json={"mode": "rebuild", "archive": True, "owner": "a@b.co"}
    )
    for _ in range(100):
        if client.get("/api/trends/job").json()["state"] != "running":
            break
        time.sleep(0.1)
    assert client.get("/api/trends/job").json()["state"] == "failed" and not called


def test_a_run_publishes_its_state_for_the_archive_pipeline_to_wait_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        trends,
        "start_archive",
        lambda owner, run: {
            "state": "started",
            "job_id": "J",
            "spec_id": "",
            "dataset_id": "",
            "error": "",
        },
    )
    got = _run_to_the_end(monkeypatch, tmp_path, archive=True, owner="a@b.co")
    published = json.loads(trends.status_path().read_text(encoding="utf-8"))
    assert published["state"] == "done" and published["run"] == got["n"]
    assert got["steps"]["start_archive_run"]["status"] == "done"
    off = _run_to_the_end(monkeypatch, tmp_path, archive=False)
    assert off["steps"]["start_archive_run"]["status"] == "skipped"


def test_a_run_that_reuses_collected_trends_collects_first_when_there_are_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from demo.api import trends

    monkeypatch.setattr(trends, "live", lambda name: [])
    assert trends._mode_of(trends.RunBody(mode="rebuild")) == "collect"
    monkeypatch.setattr(trends, "live", lambda name: [{"x": "1"}])
    assert trends._mode_of(trends.RunBody(mode="rebuild")) == "rebuild"
