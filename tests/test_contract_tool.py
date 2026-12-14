"""contract_tool and stage 5: a title is usable for a channel only when the decision, the language and the state all allow it."""

import csv
from pathlib import Path

from fastlib.channel_rules import eligible  # noqa: E402
from fastlib.contract_tool import ContractTool  # noqa: E402
from fastlib.rights_split import split_by_rights  # noqa: E402

CHANNEL = {
    "channel_id": "FC1",
    "language": "ta",
    "state": "IN-TN",
    "genres": "drama|family",
}


def _write(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def _tool(tmp_path: Path) -> ContractTool:
    (tmp_path / "contracts").mkdir()
    (tmp_path / "contracts/C1.md").write_text(
        "# Licence C1\n\n## Clauses\n\n§1.1 The Licensor grants FAST in IN.\n\n§4.1 Payment terms.\n",
        encoding="utf-8",
    )
    contract = {
        "rights_holder": "H",
        "media": "FAST",
        "exclusive": "no",
        "fast_allowed": "yes",
        "window_start": "2025-01-01",
        "window_end": "2027-01-01",
        "amends": "",
        "case": "clear",
        "note": "",
    }
    _write(tmp_path / "contract_scope.csv", [
        {"contract_id": "C1", "languages": "ta", "states": "IN-ALL"} | contract,
        {"contract_id": "C2", "languages": "ta", "states": "IN-KL"} | contract,
        {"contract_id": "C3", "languages": "te", "states": "IN-ALL"} | contract,
    ])  # fmt: skip
    _write(
        tmp_path / "title_rights_scope.csv",
        [
            {
                "title_id": t,
                "contract_id": c,
                "language": "ta",
                "states": s,
                "fast_allowed": "yes",
            }
            for t, c, s in [
                ("T1", "C1", "IN-ALL"),
                ("T2", "C2", "IN-KL"),
                ("T3", "C3", "IN-ALL"),
                ("T4", "C1", "IN-ALL"),
            ]
        ],
    )
    _write(tmp_path / "title_contracts.csv", [{"title_id": "T1", "contract_id": "C1"}])
    _write(tmp_path / "rights_decisions.csv", [
        {"title_id": "T1", "territory": "IN", "rights": "cleared", "clause_refs": "C1 §1.1", "reason": "a FAST grant covers it"},
        {"title_id": "T2", "territory": "IN", "rights": "cleared", "clause_refs": "C2 §1.1", "reason": "a FAST grant covers it"},
        {"title_id": "T3", "territory": "IN", "rights": "cleared", "clause_refs": "C3 §1.1", "reason": "a FAST grant covers it"},
        {"title_id": "T4", "territory": "IN", "rights": "not_cleared", "clause_refs": "C1 §1.1", "reason": "the window ended"},
    ])  # fmt: skip
    return ContractTool(tmp_path)


def test_a_channel_may_carry_a_title_only_when_decision_language_and_state_allow(
    tmp_path: Path,
) -> None:
    tool = _tool(tmp_path)
    assert tool.check("T1", CHANNEL)["status"] == "cleared"  # IN-ALL covers every state
    state = tool.check("T2", CHANNEL)
    assert (
        state["status"] == "state not covered"
        and "IN-KL" in state["reason"]
        and state["contract_states"] == "IN-KL"
    )
    assert (
        tool.check("T3", CHANNEL)["status"] == "language not covered"
    )  # the contract is for Telugu
    no = tool.check("T4", CHANNEL)
    assert (
        no["status"] == "not_cleared" and no["reason"] == "the window ended"
    )  # the pipeline's own answer stands
    assert tool.check("T9", CHANNEL)["status"] == "unclear"


def test_the_clause_text_and_contract_facts_come_from_the_contract(
    tmp_path: Path,
) -> None:
    tool = _tool(tmp_path)
    assert (
        tool.clause("C1 §1.1") == "§1.1 The Licensor grants FAST in IN."
        and tool.clause("C1 §9.9") == ""
        and tool.clause("C7 §1.1") == ""
    )
    ok = tool.check("T1", CHANNEL)
    assert (
        ok["rights_holder"] == "H"
        and ok["window"] == "2025-01-01 to 2027-01-01"
        and ok["clause_text"].startswith("§1.1")
    )


def test_stage_5_lists_only_titles_the_channel_can_carry(tmp_path: Path) -> None:
    tool = _tool(tmp_path)
    names = {
        "T1": {
            "title": "One",
            "language": "ta",
            "production_state": "IN-TN",
            "genre": "drama",
        },
        "T2": {
            "title": "Two",
            "language": "ta",
            "production_state": "IN-TN",
            "genre": "family",
        },
        "T3": {
            "title": "Three",
            "language": "ta",
            "production_state": "IN-TN",
            "genre": "action",
        },  # not a genre of the channel
        "T4": {
            "title": "Four",
            "language": "te",
            "production_state": "IN-AP",
            "genre": "drama",
        },  # another language and state
    }
    stage3 = [
        {
            "theme_rank": "1",
            "theme": "x",
            "title_id": t,
            "kind": "film",
            "series_id": "",
            "year": "2000",
            "genre": "drama",
            "duration_min": "100",
            "score": "5",
            "best_theme": "yes",
        }
        for t in names
    ]
    rows = split_by_rights(CHANNEL, stage3, names, tool)
    assert [(r["title_id"], r["status"], r["usable"]) for r in rows] == [
        ("T1", "cleared", "yes"),
        ("T2", "state not covered", "no"),
    ]
    assert (
        eligible(CHANNEL, names["T1"])
        and not eligible(CHANNEL, names["T3"])
        and not eligible(CHANNEL, names["T4"])
    )
