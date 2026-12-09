from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from contract.block import make_context
from contract.store import Store

from .block import Clause, ContractIn, DecideRights, DecideRightsInput

LS, LE = date(2026, 2, 1), date(2026, 2, 7)


def grant(
    cid: str,
    label: str,
    codes: list[str],
    start: date | None,
    end: date | None,
    **kw: Any,
) -> Clause:
    return Clause(contract_id=cid, label=label, ref=f"{cid} {label}", kind="grant", text="grant", rights=kw.pop("rights", ["FAST"]),
                  codes=codes, start=start, end=end, **kw)  # fmt: skip


def run(
    clauses: list[Clause],
    contracts: list[ContractIn],
    queue: list[tuple[str, str]],
    titles: Mapping[str, tuple[str, int | None]] | None = None,
) -> dict[tuple[str, str], Any]:
    store = Store()
    store.load_rows(
        "raw.rights_queue", [{"title_id": t, "territory": c} for t, c in queue]
    )
    links = [
        {"title_id": t, "contract_id": c.contract_id}
        for c in contracts
        for t in c.titles
    ]
    store.load_rows("raw.title_contracts", links)
    store.load_rows(
        "raw.contracts",
        [
            {"contract_id": c.contract_id, "rights_holder": f"H{c.contract_id}"}
            for c in contracts
        ],
    )
    tinfo = titles or {}
    store.load_rows(
        "raw.titles",
        [
            {
                "title_id": t,
                "series_id": tinfo.get(t, ("", None))[0],
                "episode_no": tinfo.get(t, ("", None))[1],
            }
            for t in {q[0] for q in queue}
        ],
    )
    out = DecideRights().run(
        DecideRightsInput(
            clauses=clauses, contracts=contracts, launch_start=LS, launch_end=LE
        ),
        make_context(store=store),
    )
    return {(r.title_id, r.territory): r for r in out.output.results}


def test_cleared_on_boundaries_and_not_cleared_one_day_short() -> None:
    c = ContractIn(contract_id="C1", amends="", titles=["T1", "T2", "T3"])
    cl = [grant("C1", "§1.1", ["IN"], LS, LE)]
    got = run(cl, [c], [("T1", "IN"), ("T1", "LK")])
    assert got[("T1", "IN")].rights == "cleared" and got[("T1", "IN")].clause_refs == [
        "C1 §1.1"
    ]
    assert got[("T1", "LK")].rights == "not_cleared"
    short = run(
        [grant("C1", "§1.1", ["IN"], LS, date(2026, 2, 6))], [c], [("T1", "IN")]
    )
    assert short[("T1", "IN")].rights == "not_cleared"
    later = run(
        [grant("C1", "§1.1", ["IN"], date(2026, 2, 8), date(2027, 1, 1))],
        [c],
        [("T1", "IN")],
    )
    assert later[("T1", "IN")].rights == "not_cleared"


def test_exclusion_overrides_grant_and_music_is_per_episode() -> None:
    c = ContractIn(contract_id="C1", amends="", titles=["E1", "E2"])
    excl = Clause(
        contract_id="C1",
        label="§2.1",
        ref="C1 §2.1",
        kind="exclusion",
        text="x",
        rights=["FAST"],
        codes=["LK"],
    )
    music = Clause(
        contract_id="C1",
        label="§3.1",
        ref="C1 §3.1",
        kind="music",
        text="m",
        scope_type="episodes",
        scope_series="S1",
        scope_episodes=[2],
    )
    cl = [grant("C1", "§1.1", ["IN", "LK"], LS, LE), excl, music]
    info = {"E1": ("S1", 1), "E2": ("S1", 2)}
    got = run(cl, [c], [("E1", "IN"), ("E1", "LK"), ("E2", "IN")], info)
    assert got[("E1", "IN")].rights == "cleared"
    assert (
        "C1 §3.1" not in got[("E1", "IN")].clause_refs
    )  # a nonapplicable music exception is not a cleared reference
    assert got[("E1", "LK")].rights == "not_cleared"
    assert got[("E2", "IN")].rights == "not_cleared"


def test_amendments_apply_in_number_order_not_file_order() -> None:
    base = ContractIn(contract_id="C9", amends="", titles=["T1"])
    a1 = ContractIn(
        contract_id="C1", amends="C9", titles=["T1"]
    )  # A1 (ids sort before A2's)
    a2 = ContractIn(contract_id="C2", amends="C9", titles=["T1"])
    cl = [
        grant("C9", "§1.1", ["IN"], LS, LE),
        Clause(contract_id="C1", label="A1 §1.1", ref="C1 A1 §1.1", kind="amend", text="a1", amend_k=1, amend_op="replace",
               amend_target="§1.1", amend_base="C9", inner=grant("C1", "A1 §1.1", ["IN"], date(2020, 1, 1), date(2021, 1, 1))),
        Clause(contract_id="C2", label="A2 §1.1", ref="C2 A2 §1.1", kind="amend", text="a2", amend_k=2, amend_op="replace",
               amend_target="§1.1", amend_base="C9", inner=grant("C2", "A2 §1.1", ["IN"], LS, LE)),
    ]  # fmt: skip
    got = run(cl, [base, a1, a2], [("T1", "IN")])
    assert got[("T1", "IN")].rights == "cleared"
    assert got[("T1", "IN")].clause_refs == ["C2 A2 §1.1"]


def test_amendment_only_changes_titles_in_its_schedule() -> None:
    base = ContractIn(contract_id="C9", amends="", titles=["T1", "T2"])
    am = ContractIn(contract_id="C1", amends="C9", titles=["T1"])
    delete = Clause(
        contract_id="C1",
        label="A1 §1.1",
        ref="C1 A1 §1.1",
        kind="amend",
        text="d",
        amend_k=1,
        amend_op="delete",
        amend_target="§2.1",
        amend_base="C9",
    )
    excl = Clause(
        contract_id="C9",
        label="§2.1",
        ref="C9 §2.1",
        kind="exclusion",
        text="x",
        rights=["FAST"],
        codes=["IN"],
    )
    cl = [grant("C9", "§1.1", ["IN"], LS, LE), excl, delete]
    got = run(cl, [base, am], [("T1", "IN"), ("T2", "IN")])
    assert (
        got[("T1", "IN")].rights == "cleared"
        and "C1 A1 §1.1" in got[("T1", "IN")].clause_refs
    )
    assert got[("T2", "IN")].rights == "not_cleared"


def test_unclear_cases_and_conflict() -> None:
    c = ContractIn(contract_id="C1", amends="", titles=["T1"])
    amb = run(
        [grant("C1", "§1.1", ["IN"], LS, LE, rights=[], ambiguous=True)],
        [c],
        [("T1", "IN")],
    )
    assert amb[("T1", "IN")].rights == "unclear"
    nodate = run([grant("C1", "§1.1", ["IN"], None, LE)], [c], [("T1", "IN")])
    assert nodate[("T1", "IN")].rights == "unclear"
    ruled_out = run(
        [grant("C1", "§1.1", ["IN"], None, date(2026, 1, 1))], [c], [("T1", "IN")]
    )
    assert ruled_out[("T1", "IN")].rights == "unclear"
    c2 = ContractIn(contract_id="C2", amends="", titles=["T1"])
    both = run(
        [
            grant("C1", "§1.1", ["IN"], LS, LE, exclusive=True),
            grant("C2", "§1.1", ["IN"], LS, LE, exclusive=True),
        ],
        [c, c2],
        [("T1", "IN")],
    )
    assert both[("T1", "IN")].rights == "unclear"


def test_unreadable_fast_clause_is_never_cleared() -> None:
    c = ContractIn(contract_id="C1", amends="", titles=["T1"])
    unk = Clause(
        contract_id="C1",
        label="§4.1",
        ref="C1 §4.1",
        kind="unknown",
        text="FAST side letter",
    )
    got = run([grant("C1", "§1.1", ["IN"], LS, LE), unk], [c], [("T1", "IN")])
    assert got[("T1", "IN")].rights == "unclear"


def part(cid: str, label: str, kind: str, **kw: Any) -> Clause:
    return Clause(
        contract_id=cid, label=label, ref=f"{cid} {label}", kind=kind, text=kind, **kw
    )


def test_a_grant_spread_over_rights_territory_and_period_clauses() -> None:
    c = ContractIn(contract_id="C1", amends="", titles=["T1"])
    cl = [
        part("C1", "§3.1", "rights", rights=["FAST", "TVOD"]),
        part("C1", "§3.2", "territory", codes=["IN", "LK"]),
        part("C1", "§4.1", "period", start=LS, end=LE),
    ]
    got = run(cl, [c], [("T1", "IN"), ("T1", "GB")])
    assert got[("T1", "IN")].rights == "cleared"
    assert got[("T1", "IN")].clause_refs == ["C1 §3.1", "C1 §3.2", "C1 §4.1"]
    assert got[("T1", "GB")].rights == "not_cleared"
    no_fast = run(
        [part("C1", "§3.1", "rights", rights=["AVOD"]), *cl[1:]], [c], [("T1", "IN")]
    )
    assert no_fast[("T1", "IN")].rights == "not_cleared"


def test_conditional_ambiguous_and_missing_period_parts_are_unclear() -> None:
    c = ContractIn(contract_id="C1", amends="", titles=["T1"])
    terr = part("C1", "§3.2", "territory", codes=["IN"])
    period = part("C1", "§4.1", "period", start=LS, end=LE)
    cond = run(
        [part("C1", "§3.1", "rights", rights=["FAST"], conditional=True), terr, period],
        [c],
        [("T1", "IN")],
    )
    assert cond[("T1", "IN")].rights == "unclear"
    vague = run(
        [part("C1", "§3.1", "rights", ambiguous=True), terr, period],
        [c],
        [("T1", "IN")],
    )
    assert vague[("T1", "IN")].rights == "unclear"
    open_end = run(
        [
            part("C1", "§3.1", "rights", rights=["FAST"]),
            terr,
            part("C1", "§4.1", "period", start=LS),
        ],
        [c],
        [("T1", "IN")],
    )
    assert open_end[("T1", "IN")].rights == "unclear"
    later_start = run(
        [
            part("C1", "§3.1", "rights", rights=["FAST"]),
            terr,
            part("C1", "§4.1", "period", start=date(2026, 3, 1)),
        ],
        [c],
        [("T1", "IN")],
    )
    assert later_start[("T1", "IN")].rights == "unclear"


def test_two_contracts_that_disagree_about_the_week_conflict() -> None:
    a = ContractIn(contract_id="C1", amends="", titles=["T1"])
    b = ContractIn(contract_id="C2", amends="", titles=["T1"])
    ended = grant("C2", "§1.1", ["IN"], date(2020, 1, 1), date(2025, 1, 1))
    got = run([grant("C1", "§1.1", ["IN"], LS, LE), ended], [a, b], [("T1", "IN")])
    assert got[("T1", "IN")].rights == "unclear"
    same = run(
        [grant("C1", "§1.1", ["IN"], LS, LE), grant("C2", "§1.1", ["IN"], LS, LE)],
        [a, b],
        [("T1", "IN")],
    )
    assert same[("T1", "IN")].rights == "cleared"


def test_partial_grants_cannot_be_unioned_to_clear() -> None:
    a = ContractIn(contract_id="C1", amends="", titles=["T1"])
    b = ContractIn(contract_id="C2", amends="", titles=["T1"])
    got = run(
        [
            grant("C1", "§1.1", ["IN"], LS, date(2026, 2, 3)),
            grant("C2", "§1.1", ["IN"], date(2026, 2, 4), LE),
        ],
        [a, b],
        [("T1", "IN")],
    )
    assert got[("T1", "IN")].rights == "not_cleared"


def test_unclear_pattern_precedes_an_additional_clear_grant() -> None:
    a = ContractIn(contract_id="C1", amends="", titles=["T1"])
    b = ContractIn(contract_id="C2", amends="", titles=["T1"])
    got = run(
        [
            grant("C1", "§1.1", ["IN"], LS, LE),
            grant("C2", "§1.1", ["IN"], LS, LE, conditional=True),
        ],
        [a, b],
        [("T1", "IN")],
    )
    assert got[("T1", "IN")].rights == "unclear"
    evidence = got[("T1", "IN")].evidence[0]
    assert evidence.source == "contracts/C2.md" and evidence.id == "C2 §1.1"
