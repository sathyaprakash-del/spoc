"""Statement 7: the generator meets the statement, and the whole use case passes on its data.

These tests generate a data set once (a few seconds), then check the generator's promises
(sizes, planted counts, seed behaviour) and run the use case unattended on it.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import shutil
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from contract.scoring import load_results
from research import eval as research_eval
from usecase.run import ROOT, run_usecase

SEED = 5


def _load_generator() -> ModuleType:
    spec = importlib.util.spec_from_file_location("gen7", ROOT / "data" / "generate.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["gen7"] = module
    spec.loader.exec_module(module)
    return module


def _digest(folder: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(folder).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("data") / "seed5"
    _load_generator().generate(SEED, out)  # runs the generator's own self-checks
    return out


def _key(data: Path) -> dict[str, Any]:
    return dict(
        json.loads((data / "_key" / "answer_key.json").read_text(encoding="utf-8"))[
            "records"
        ]
    )


def test_every_binding_file_and_column_is_written(data: Path) -> None:
    binding = {
        "titles.csv": ["title_id", "series_id", "episode_no", "kind", "year", "genre", "cast", "duration_min", "synopsis", "storage_tier"],
        "contracts.csv": ["contract_id", "rights_holder", "file", "amends"],
        "title_contracts.csv": ["title_id", "contract_id"],
        "territories.csv": ["territory_code", "region"],
        "rights_queue.csv": ["title_id", "territory"],
        "viewing_monthly.csv": ["title_id", "genre", "territory", "month", "viewing_hours"],
        "topics.csv": ["topic", "genre", "year_from", "year_to", "cast_member"],
        "trends_weekly.csv": ["topic", "territory", "week", "search_interest"],
        "events.csv": ["event_id", "date", "territory", "kind", "description", "related_topic"],
        "ad_demand_weekly.csv": ["genre", "territory", "week", "fill_rate", "cpm"],
        "costs.csv": ["key", "value"],
    }  # fmt: skip
    for name, columns in binding.items():
        with (data / name).open(encoding="utf-8") as f:
            header = next(csv.reader(f))
        assert set(columns) <= set(header), name
    assert (data / "meta.json").exists() and (
        data / "_key" / "answer_key.json"
    ).exists()


def test_sizes_and_planted_counts(data: Path) -> None:
    key = _key(data)

    def rows(name: str) -> list[dict[str, str]]:
        with (data / name).open(encoding="utf-8") as f:
            return list(csv.DictReader(f))

    assert len(rows("titles.csv")) == 5000
    assert len(rows("territories.csv")) == 15
    assert len(rows("contracts.csv")) >= 500
    assert len(list((data / "contracts").glob("*.md"))) == len(rows("contracts.csv"))
    assert len(rows("rights_queue.csv")) >= 1500
    assert len({r["topic"] for r in rows("topics.csv")}) >= 100
    assert len(rows("events.csv")) >= 50
    assert len({r["week"] for r in rows("trends_weekly.csv")}) == 156  # 3 years
    assert len({r["week"] for r in rows("ad_demand_weekly.csv")}) == 52
    labels = Counter(r["expected_rights"] for r in key["rights"])
    n = sum(labels.values())
    assert labels["unclear"] >= 0.25 * n and labels["not_cleared"] >= 0.25 * n
    tags = Counter(t for r in key["rights"] for t in r["tags"])
    for tag in (
        "territory_split",
        "window_later",
        "amendment",
        "missing_episode",
        "music_partial",
    ):
        assert tags[tag] >= 2, tag
    themes = key["themes"]
    assert sum(t["expected_decision"] == "go" for t in themes) == 6
    assert Counter(
        t["trap_reason"] for t in themes if t["expected_decision"] == "no_go"
    ) == {
        "no_fast_rights": 1,
        "music": 1,
        "window_ended": 1,
    }
    queue_titles = {r["title_id"] for r in rows("rights_queue.csv")}
    assert {t["title_id"] for t in key["titles"]} == queue_titles


def test_same_seed_same_files_and_new_seed_new_documents(
    data: Path, tmp_path: Path
) -> None:
    gen = _load_generator()
    gen.generate(SEED, tmp_path / "again")
    assert _digest(tmp_path / "again") == _digest(data)
    gen.generate(SEED + 1, tmp_path / "other")
    a = sorted((data / "contracts").glob("*.md"))[0].read_text(encoding="utf-8")
    b = sorted((tmp_path / "other" / "contracts").glob("*.md"))[0].read_text(
        encoding="utf-8"
    )
    assert a != b
    assert _digest(tmp_path / "other") != _digest(data)


def test_unplanted_filler_needs_no_action(data: Path) -> None:
    """Pairs without any tag are the plain ones: a keyword-free reading must still decide them."""
    key = _key(data)
    plain = [r for r in key["rights"] if not r["tags"]]
    assert plain and any(r["expected_rights"] == "cleared" for r in plain)


def test_pipeline_passes_the_statement_pass_test(data: Path, tmp_path: Path) -> None:
    results_path = tmp_path / "results.json"
    run = run_usecase(
        ROOT / "usecase" / "usecase.yaml",
        data_dir=data,
        unattended=True,
        results_out=results_path,
        write_record=False,
        model=None,
        log=lambda _line: None,
    )
    assert run.record.status == "ok"
    lines = research_eval.score(results_path, data)
    text = "\n".join(lines)
    assert "**Overall: PASS**" in text, text
    results = load_results(results_path)
    assert results.complete and set(results.records) == {
        "rights",
        "channels",
        "schedule",
        "titles",
    }


def test_results_are_written_without_a_key_and_with_reordered_columns(
    data: Path, tmp_path: Path
) -> None:
    """The judges remove _key/. Another team's CSVs may order columns differently or add some."""
    other = tmp_path / "other_team"
    shutil.copytree(data, other)
    shutil.rmtree(other / "_key")
    for path in other.glob("*.csv"):
        with path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        header = list(rows[0])
        header = [*reversed(header), "extra_column"]
        with path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=header)
            w.writeheader()
            for r in rows:
                w.writerow({**r, "extra_column": "x"})
    results_path = tmp_path / "results.json"
    run = run_usecase(
        ROOT / "usecase" / "usecase.yaml",
        data_dir=other,
        unattended=True,
        results_out=results_path,
        write_record=False,
        model=None,
        log=lambda _line: None,
    )
    assert run.record.status == "ok" and results_path.exists()
    mine = load_results(results_path)
    reference = tmp_path / "reference.json"
    run_usecase(
        ROOT / "usecase" / "usecase.yaml",
        data_dir=data,
        unattended=True,
        results_out=reference,
        write_record=False,
        model=None,
        log=lambda _line: None,
    )
    ref = load_results(reference)
    assert len(mine.records["rights"]) == len(ref.records["rights"])
    assert [r.model_dump()["rights"] for r in mine.records["rights"]] == [
        r.model_dump()["rights"] for r in ref.records["rights"]
    ]
