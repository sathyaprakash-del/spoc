"""The whole Archive to FAST channel use case, run unattended and offline on a small Indian archive.

The archive is built from the regional lists (`base`), the live trends are a few fixed topics, and `scout.build_out`
writes the trend files and the record the first step checks. Nothing here reads the network or a model.
"""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import pytest

from contract.scoring import load_results
from research import eval as research_eval
from scout.build_out import build
from tests.helpers import make_input, rows, topic
from usecase.run import ROOT, run_usecase


@pytest.fixture(autouse=True)
def _no_trends_status(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The real Trends finder's state must not leak into a test: here no Trends finder run has been recorded."""
    monkeypatch.setenv("SPOC_TRENDS_STATUS", str(tmp_path / "no_such_status.json"))


def _checked(folder: Path) -> None:
    """The evidence check the Trends finder saves: every trend passed, on these very events."""
    events = rows(folder / "live" / "trend_events.csv")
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


@pytest.fixture(scope="module")
def data(base: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = make_input(
        base,
        tmp_path_factory.mktemp("pipeline"),
        [
            topic("T1", "Makkal Kaavalan"),
            topic("T2", "Aaruguru Pativratalu", archive_genre="comedy"),
        ],
    )
    _checked(folder)
    build(folder)
    return folder


def _run(data: Path, out: Path):  # type: ignore[no-untyped-def]
    return run_usecase(
        ROOT / "usecase" / "usecase.yaml",
        data_dir=data,
        unattended=True,
        results_out=out,
        write_record=False,
        model=None,
        log=lambda _line: None,
    )


def test_the_trend_record_lets_the_run_through_and_the_archive_is_indian(
    data: Path,
) -> None:
    assert rows(data / "output" / "trend_run.csv")[0]["status"] == "success"
    assert [
        r["territory_code"] for r in rows(data / "constant" / "territories.csv")
    ] == ["IN"]
    assert {r["territory"] for r in rows(data / "constant" / "rights_queue.csv")} == {
        "IN"
    }
    assert {r["territory"] for r in rows(data / "output" / "trends_weekly.csv")} == {
        "IN"
    }


def test_the_use_case_runs_and_rights_pass_offline(data: Path, tmp_path: Path) -> None:
    results = tmp_path / "results.json"
    run = _run(data, results)
    assert run.record.status == "ok"
    assert [s.step_id for s in run.record.steps][:2] == ["wait_trends", "trend_gate"]
    text = "\n".join(research_eval.score(results, data))
    assert (
        "Wrongly cleared (cleared when truth is not_cleared or unclear): 0" in text
    ), text
    loaded = load_results(results)
    assert loaded.complete and set(loaded.records) == {
        "rights",
        "channels",
        "schedule",
        "titles",
        "theme_matches",
    }


def test_a_run_on_trends_that_were_never_checked_stops_at_the_gate(
    base: Path, tmp_path: Path
) -> None:
    folder = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    build(folder)  # no evidence check was saved: the record says not_checked
    assert rows(folder / "output" / "trend_run.csv")[0]["status"] == "not_checked"
    run = _run(folder, tmp_path / "results.json")
    assert run.record.status == "failed"
    assert [(s.step_id, s.status) for s in run.record.steps] == [
        ("wait_trends", "ok"),
        ("trend_gate", "failed"),
    ]


def test_results_are_written_without_a_key_and_with_reordered_columns(
    data: Path, tmp_path: Path
) -> None:
    """The judges remove _key/. Another team's CSVs may order columns differently or add some."""
    other = tmp_path / "other_team"
    shutil.copytree(data, other, ignore=shutil.ignore_patterns("live", "regional"))
    shutil.rmtree(other / "constant" / "_key")
    for path in [*other.glob("*.csv"), *(other / "constant").glob("*.csv")]:
        with path.open(encoding="utf-8", newline="") as f:
            table = list(csv.DictReader(f))
        header = [*reversed(list(table[0])), "extra_column"]
        with path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=header)
            w.writeheader()
            for r in table:
                w.writerow({**r, "extra_column": "x"})
    mine_path, reference_path = tmp_path / "mine.json", tmp_path / "reference.json"
    assert _run(other, mine_path).record.status == "ok"
    _run(data, reference_path)
    mine, ref = load_results(mine_path), load_results(reference_path)
    assert [r.model_dump()["rights"] for r in mine.records["rights"]] == [
        r.model_dump()["rights"] for r in ref.records["rights"]
    ]
