from __future__ import annotations

import json

from contract.block import make_context
from contract.model import FakeModel
from contract.store import Store

from .block import CheckInput, CheckThemeMatches


def _store() -> Store:
    store = Store()
    store.load_rows(
        "raw.titles_regional",
        [
            {"title_id": "T1", "synopsis": "An inspector hunts a murder."},
            {"title_id": "T2", "synopsis": "A police-themed birthday prank."},
        ],
    )
    return store


def _match(key: str) -> dict[str, object]:
    return {
        "theme": "police", "key": key, "title": key, "kind": "movie", "year": 2001, "genre": "crime", "cast": "A", "why": "story: police",
        "title_ids": [key], "rights": "cleared", "slot": "ready for a slot",
    }  # fmt: skip


def test_the_agent_rejects_a_match_that_only_shares_a_word() -> None:
    answer = {
        "verdicts": [
            {"key": "T1", "fits": True, "note": "a murder case"},
            {"key": "T2", "fits": False, "note": "a prank"},
        ]
    }
    model = FakeModel(
        [json.dumps({"thought": "done", "tool": "final_answer", "args": answer})]
    )
    out = (
        CheckThemeMatches()
        .run(
            CheckInput(matches=[_match("T1"), _match("T2")]),
            make_context(store=_store(), model=model),
        )
        .output
    )
    by = {r["key"]: r for r in out.results}
    assert by["T1"]["agent_check"] == "fits" and by["T1"]["slot"] == "ready for a slot"
    assert (
        by["T2"]["agent_check"] == "does not fit"
        and by["T2"]["slot"] == "left out by the checker"
    )
    assert (out.checked, out.rejected) == (2, 1)


def test_without_a_model_every_match_is_marked_not_checked() -> None:
    out = (
        CheckThemeMatches()
        .run(CheckInput(matches=[_match("T1")]), make_context(store=_store()))
        .output
    )
    assert (
        out.results[0]["agent_check"] == "not checked"
        and out.results[0]["slot"] == "ready for a slot"
    )
