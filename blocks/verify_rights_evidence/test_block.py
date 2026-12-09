from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from contract.block import make_context
from contract.store import Store

from .block import Input, VerifyRightsEvidence

LS, LE = date(2026, 2, 8), date(2026, 2, 14)
GRANT = "The Licensee may exhibit the Titles by FAST channels in IN from 2026-01-01 to 2027-01-01, both dates included."


def _store(tmp_path: Path, queue: list[str] | None = None) -> Store:
    folder = tmp_path / "contracts"
    folder.mkdir()
    (folder / "C0001.md").write_text(
        f"# Agreement C0001\n\n## Clauses\n\n§1.1 {GRANT}\n\n## Schedule A: Titles\n\nT0001, T0002\n",
        encoding="utf-8",
    )
    pairs = queue or ["T0001,IN", "T0002,LK"]
    (tmp_path / "rights_queue.csv").write_text(
        "title_id,territory\n" + "\n".join(pairs) + "\n"
    )
    (tmp_path / "title_contracts.csv").write_text(
        "title_id,contract_id\nT0001,C0001\nT0002,C0001\n"
    )
    store = Store()
    store.load_dir(tmp_path)
    return store


def _clause(**kw: Any) -> dict[str, Any]:
    base = {
        "ref": "C0001 §1.1",
        "contract_id": "C0001",
        "text": GRANT,
        "kind": "grant",
        "rights": ["FAST"],
        "codes": ["IN"],
        "start": "2026-01-01",
        "end": "2027-01-01",
    }
    return {**base, **kw}


def _run(
    store: Store, rights: list[dict[str, Any]], clauses: list[dict[str, Any]]
) -> Any:
    inputs = Input(
        rights=rights,
        clauses=clauses,
        contracts=[{"contract_id": "C0001", "amends": ""}],
        launch_start=LS,
        launch_end=LE,
    )
    return VerifyRightsEvidence().run(inputs, make_context(store=store)).output


def _rights(**kw: Any) -> list[dict[str, Any]]:
    cleared = {
        "title_id": "T0001",
        "territory": "IN",
        "rights": "cleared",
        "clause_refs": ["C0001 §1.1"],
    }
    other = {
        "title_id": "T0002",
        "territory": "LK",
        "rights": "not_cleared",
        "clause_refs": [],
    }
    return [{**cleared, **kw}, other]


def test_a_cleared_pair_with_real_supporting_clauses_stays_cleared(
    tmp_path: Path,
) -> None:
    out = _run(_store(tmp_path), _rights(), [_clause()])
    assert [r["rights"] for r in out.results] == ["cleared", "not_cleared"]
    assert out.issues == []


def test_a_cleared_pair_whose_clause_does_not_exist_is_held(tmp_path: Path) -> None:
    out = _run(_store(tmp_path), _rights(clause_refs=["C0001 §9.9"]), [_clause()])
    assert out.results[0]["rights"] == "unclear"
    assert "held" in out.summary and len(out.issues) == 1


def test_a_clause_that_does_not_cover_the_week_or_territory_is_held(
    tmp_path: Path,
) -> None:
    (tmp_path / "short").mkdir()
    (tmp_path / "territory").mkdir()
    short = _run(_store(tmp_path / "short"), _rights(), [_clause(end="2026-02-10")])
    assert short.results[0]["rights"] == "unclear"
    elsewhere = _run(_store(tmp_path / "territory"), _rights(), [_clause(codes=["LK"])])
    assert elsewhere.results[0]["rights"] == "unclear"


def test_a_conditional_grant_cannot_support_clearance(tmp_path: Path) -> None:
    out = _run(_store(tmp_path), _rights(), [_clause(conditional=True)])
    assert out.results[0]["rights"] == "unclear"


def test_every_queue_pair_needs_exactly_one_result(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="exactly one result"):
        _run(_store(tmp_path), _rights()[:1], [_clause()])
