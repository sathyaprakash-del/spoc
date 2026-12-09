from __future__ import annotations

from typing import Any

from contract.block import make_context
from contract.store import Store

from .block import BuildMediaGraph, Input


def _store() -> Store:
    store = Store()
    store.load_rows(
        "raw.titles",
        [
            {"title_id": "T1", "series_id": "S1", "episode_no": 1},
            {"title_id": "T2", "series_id": None, "episode_no": None},
        ],
    )
    store.load_rows(
        "raw.contracts",
        [
            {"contract_id": "C1", "rights_holder": "Acme", "amends": None},
            {"contract_id": "C2", "rights_holder": "Acme", "amends": "C1"},
        ],
    )
    store.load_rows(
        "raw.territories",
        [
            {"territory_code": "IN", "region": "South Asia"},
            {"territory_code": "LK", "region": "South Asia"},
        ],
    )
    store.load_rows("raw.title_contracts", [{"title_id": "T1", "contract_id": "C1"}])
    return store


def _clauses() -> list[dict[str, Any]]:
    return [
        {
            "ref": "C1 §1.1",
            "contract_id": "C1",
            "text": "grant",
            "kind": "grant",
            "codes": ["IN", "LK"],
        },
        {
            "ref": "C1 §2.1",
            "contract_id": "C1",
            "text": "exclusion",
            "kind": "exclusion",
            "codes": ["LK"],
        },
        {
            "ref": "C2 A1 §1.1",
            "contract_id": "C2",
            "text": "replaced",
            "kind": "amend",
            "amend_op": "replace",
            "amend_base": "C1",
            "amend_target": "§1.1",
            "codes": [],
        },
    ]


def test_graph_links_titles_contracts_clauses_and_territories() -> None:
    result = BuildMediaGraph().run(
        Input(clauses=_clauses()), make_context(store=_store())
    )
    graph = result.output.graph
    nodes = {n.id: n.type for n in graph.nodes}
    assert (
        nodes["T1"] == "title" and nodes["S1"] == "series" and nodes["C1"] == "contract"
    )
    assert (
        nodes["holder:Acme"] == "rights_holder"
        and nodes["region:South Asia"] == "region"
    )
    assert nodes["C1 §1.1"] == "clause"
    edges = {(e.source, e.target, e.type) for e in graph.edges}
    assert ("T1", "S1", "part_of") in edges
    assert ("T1", "C1", "licensed_by") in edges
    assert ("C2", "C1", "amends") in edges
    assert ("IN", "region:South Asia", "belongs_to_region") in edges
    assert ("C1 §2.1", "LK", "excludes_in") in edges
    assert ("C1 §1.1", "IN", "mentions_territory") in edges
    assert ("C2 A1 §1.1", "C1 §1.1", "replaces") in edges


def test_the_graph_is_built_from_public_tables_only() -> None:
    store = _store()
    result = BuildMediaGraph().run(Input(clauses=[]), make_context(store=store))
    assert all(r.kind in ("read", "load") for r in result.record.reads)
    assert result.record.writes == []
