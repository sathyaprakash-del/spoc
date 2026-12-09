from __future__ import annotations

from typing import Any

from contract.block import make_context
from contract.graph import GraphFile, NodeSpec
from contract.model import FakeModel
from contract.store import Store

from .block import Input, ReviewContractClauses

GRAPH = GraphFile(nodes=[NodeSpec(id="C1", type="contract")], edges=[])


def _clauses() -> list[dict[str, Any]]:
    return [
        {
            "ref": "C1 §1.1",
            "kind": "grant",
            "text": "FAST in IN from 2026-01-01 to 2027-01-01",
        },
        {"ref": "C1 §1.2", "kind": "unknown", "text": "FAST side letter for IN"},
        {
            "ref": "C1 §1.3",
            "kind": "rights",
            "text": "digital rights",
            "ambiguous": True,
        },
    ]


def test_without_a_model_uncertain_clauses_are_kept_as_they_are() -> None:
    result = ReviewContractClauses().run(
        Input(clauses=_clauses(), graph=GRAPH), make_context(store=Store())
    )
    got = {c["ref"]: c["kind"] for c in result.output.clauses}
    assert got == {"C1 §1.1": "grant", "C1 §1.2": "unknown", "C1 §1.3": "rights"}
    assert [r["ref"] for r in result.output.reviews] == [
        "C1 §1.2",
        "C1 §1.3",
    ]  # the clear grant is not reviewed
    assert all(r["stop"] == "offline fallback" for r in result.output.reviews)


def test_a_failing_model_never_turns_an_unclear_clause_into_a_grant() -> None:
    model = FakeModel([])  # raises as soon as it is called
    ctx = make_context(store=Store(), model=model)
    result = ReviewContractClauses().run(Input(clauses=_clauses(), graph=GRAPH), ctx)
    got = {c["ref"]: c["kind"] for c in result.output.clauses}
    assert got["C1 §1.2"] == "unknown" and got["C1 §1.3"] == "rights"
    assert all(r["stop"] == "model_error" for r in result.output.reviews)


def test_the_case_cap_limits_how_many_clauses_reach_the_model() -> None:
    model = FakeModel([])
    ctx = make_context(store=Store(), model=model, settings={"max_cases": 1})
    result = ReviewContractClauses().run(Input(clauses=_clauses(), graph=GRAPH), ctx)
    assert len(result.output.reviews) == 2
    assert len(model.seen) <= 1
