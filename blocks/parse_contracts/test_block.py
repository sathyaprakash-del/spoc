from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from contract.block import make_context
from contract.model import FakeModel
from contract.store import Store

from .block import (
    Known,
    ParseContracts,
    ParseContractsInput,
    parse_body,
    parse_clause,
    split_clauses,
    window_of,
)

REGIONS = {"South Asia": ["IN", "BD", "LK", "NP"], "Europe": ["GB"]}


def test_grant_with_region_and_long_dates() -> None:
    c = parse_body(
        "C1",
        "§1.1",
        "Acme (the Licensor) grants the Licensee the non-exclusive right to exhibit the Titles in Schedule A by "
        "FAST channels in South Asia from 1 March 2026 to 31 March 2027, both dates included.",
        REGIONS,
    )
    assert c.kind == "grant" and c.rights == ["FAST"]
    assert c.codes == ["BD", "IN", "LK", "NP"]
    assert (c.start, c.end) == (date(2026, 3, 1), date(2027, 3, 31))
    assert not c.exclusive and not c.ambiguous


def test_exclusive_and_ambiguous_and_missing_dates() -> None:
    ex = parse_body(
        "C1",
        "§1.1",
        "The Licensee holds an exclusive licence for FAST channels in GB from 2026-01-01 until 2027-01-01, inclusive. exclusive licence",
        REGIONS,
    )
    assert ex.exclusive
    amb = parse_body(
        "C1",
        "§1.1",
        "The Licensee may exhibit the Titles on streaming services in GB between 2026-01-01 and 2027-01-01.",
        REGIONS,
    )
    assert amb.kind == "grant" and amb.ambiguous and amb.rights == []
    nostart = parse_body(
        "C1",
        "§1.1",
        "The Licensee may exhibit the Titles by means of FAST channels within IN, with the licence ending on 2027-05-01 and the commencement date still to be agreed.",
        REGIONS,
    )
    assert (nostart.start, nostart.end) == (None, date(2027, 5, 1))
    noend = parse_body(
        "C1",
        "§1.1",
        "The Licensor grants the Licensee the right to exhibit the Titles by FAST channels in IN, commencing on 2026-02-01; the expiry of the licence period will be confirmed in writing.",
        REGIONS,
    )
    assert (noend.start, noend.end) == (date(2026, 2, 1), None)
    assert window_of("no dates here") == (None, None)


def test_exclusion_music_and_decoys() -> None:
    e = parse_body(
        "C1",
        "§2.1",
        "The Licensor expressly excludes FAST channels exhibition of the Titles in LK; this exclusion overrides any grant in this agreement.",
        REGIONS,
    )
    assert e.kind == "exclusion" and e.codes == ["LK"] and not e.all_rights
    ea = parse_body(
        "C1",
        "§2.1",
        "All rights in LK are reserved by the Licensor and are excluded from every grant in this agreement.",
        REGIONS,
    )
    assert ea.kind == "exclusion" and ea.all_rights
    m = parse_body(
        "C1",
        "§3.1",
        "Music embedded in episodes 3, 5 and 7 of series S012 has not been cleared for FAST exhibition in IN; episodes 3, 5 and 7 of series S012 is excluded from every grant in this agreement.",
        REGIONS,
    )
    assert (m.kind, m.scope_type, m.scope_series, m.scope_episodes, m.codes) == (
        "music",
        "episodes",
        "S012",
        [3, 5, 7],
        ["IN"],
    )
    ok = parse_body(
        "C1",
        "§3.2",
        "Music in the Titles has been cleared for exhibition in the territories and rights granted in this agreement.",
        REGIONS,
    )
    assert ok.kind == "other"
    ret = parse_body(
        "C1",
        "§4.1",
        "The Licensor retains all FAST rights in GB unless a separate grant clause in this agreement says otherwise.",
        REGIONS,
    )
    assert ret.kind == "other"
    avod = parse_body(
        "C1",
        "§1.2",
        "Acme (the Licensor) grants the Licensee the non-exclusive right to exhibit the Titles in Schedule A by AVOD (ad-supported on demand) services in IN from 2026-01-01 to 2027-01-01, both dates included.",
        REGIONS,
    )
    assert avod.kind == "grant" and avod.rights == ["AVOD"]


def test_amendments() -> None:
    head = re.match(
        r"^(?:(A(\d+)) )?(§\d+\.\d+)\s+(.*)$",
        "A2 §1.1 Clause §1.2 of C0005 is deleted and replaced in its entirety with the following: The Licensor licenses the Titles listed in Schedule A for FAST channels in IN. The licence period starts on 2026-01-01 and ends on 2027-01-01, inclusive.",
    )
    assert head
    c = parse_clause("C9", head, head.group(4), REGIONS)
    assert c.kind == "amend" and c.amend_op == "replace" and c.amend_k == 2
    assert (c.amend_target, c.amend_base, c.ref) == ("§1.2", "C0005", "C9 A2 §1.1")
    assert c.inner and c.inner.kind == "grant" and c.inner.end == date(2027, 1, 1)
    d = re.match(
        r"^(?:(A(\d+)) )?(§\d+\.\d+)\s+(.*)$",
        "A1 §1.1 Clause §2.1 of C0005 is deleted.",
    )
    assert d
    dc = parse_clause("C9", d, d.group(4), REGIONS)
    assert dc.amend_op == "delete" and dc.amend_target == "§2.1" and dc.inner is None
    a = re.match(
        r"^(?:(A(\d+)) )?(§\d+\.\d+)\s+(.*)$",
        "A1 §1.1 The following new clause is added to C0005: The Licensee may exhibit the Titles by means of FAST channels within LK from 2026-01-01 to 2027-01-01 (inclusive).",
    )
    assert a
    ac = parse_clause("C9", a, a.group(4), REGIONS)
    assert ac.amend_op == "add" and ac.inner and ac.inner.codes == ["LK"]


def test_split_clauses_joins_continuation_lines() -> None:
    text = "# T\n\n## Clauses\n\n§1.1 first line\ncontinues here\n\n§1.2 second\n\n## Schedule A: Titles\n\n- T1\n- T2\n"
    got = [(m.group(3), b) for m, b in split_clauses(text)]
    assert got == [("§1.1", "first line continues here"), ("§1.2", "second")]


def test_block_reads_documents(tmp_path: Path) -> None:
    folder = tmp_path / "contracts"
    folder.mkdir()
    (folder / "C1.md").write_text(
        "# Content Licence Agreement C1\n\n## Clauses\n\n§1.1 The Licensor grants the Licensee the right to exhibit the Titles by FAST channels in GB from 2026-01-01 to 2027-01-01, both dates included.\n\n## Schedule A: Titles\n\n- T1\n- T2\n",
        encoding="utf-8",
    )
    (tmp_path / "contracts.csv").write_text(
        "contract_id,rights_holder,file,amends\nC1,Acme,contracts/C1.md,\n"
    )
    (tmp_path / "territories.csv").write_text(
        "territory_code,region\nGB,Europe\nIN,South Asia\n"
    )
    (tmp_path / "titles.csv").write_text("title_id,series_id,episode_no\nT1,,\nT2,,\n")
    store = Store()
    store.load_dir(tmp_path)
    result = ParseContracts().run(ParseContractsInput(), make_context(store=store))
    assert [c.kind for c in result.output.clauses] == ["grant"]
    assert result.output.contracts[0].titles == ["T1", "T2"]
    assert result.output.unknown_clauses == 0


def test_unknown_clauses_go_to_the_model_in_batches_under_a_cap(tmp_path: Path) -> None:
    folder = tmp_path / "contracts"
    folder.mkdir()
    lines = "\n\n".join(
        f"§1.{i} The Titles may be shown on FAST in GB per the side letter."
        for i in range(1, 6)
    )
    (folder / "C1.md").write_text(
        f"## Clauses\n\n{lines}\n\n## Schedule A: Titles\n\n- T1\n", encoding="utf-8"
    )
    (tmp_path / "contracts.csv").write_text(
        "contract_id,rights_holder,file,amends\nC1,Acme,contracts/C1.md,\n"
    )
    (tmp_path / "territories.csv").write_text("territory_code,region\nGB,Europe\n")
    (tmp_path / "titles.csv").write_text("title_id,series_id,episode_no\nT1,,\n")
    store = Store()
    store.load_dir(tmp_path)
    item = '{"index": %d, "kind": "grant", "rights": ["FAST"], "codes": ["GB"], "start": "2026-01-01", "end": "2027-01-01"}'
    model = FakeModel(['{"items": [' + ", ".join(item % i for i in range(2)) + "]}"])
    ctx = make_context(
        store=store,
        model=model,
        settings={"use_model": True, "max_model_calls": 1, "batch_size": 2},
    )
    result = ParseContracts().run(ParseContractsInput(), ctx)
    assert result.output.model_read == 2
    assert result.output.unknown_clauses == 3  # the cap of one call (two clauses) held
    assert len(model.calls) == 1
    read = [c for c in result.output.clauses if c.method == "model"]
    assert [(c.kind, c.codes, c.start) for c in read] == [
        ("grant", ["GB"], date(2026, 1, 1))
    ] * 2


def test_a_failing_model_leaves_clauses_unknown(tmp_path: Path) -> None:
    folder = tmp_path / "contracts"
    folder.mkdir()
    (folder / "C1.md").write_text(
        "## Clauses\n\n§1.1 FAST side letter for GB.\n\n## Schedule A: Titles\n\n- T1\n",
        encoding="utf-8",
    )
    (tmp_path / "contracts.csv").write_text(
        "contract_id,rights_holder,file,amends\nC1,Acme,contracts/C1.md,\n"
    )
    (tmp_path / "territories.csv").write_text("territory_code,region\nGB,Europe\n")
    (tmp_path / "titles.csv").write_text("title_id,series_id,episode_no\nT1,,\n")
    store = Store()
    store.load_dir(tmp_path)
    ctx = make_context(
        store=store, model=FakeModel([]), settings={"use_model": True}
    )  # runs out of replies
    result = ParseContracts().run(ParseContractsInput(), ctx)
    assert result.output.model_read == 0 and result.output.unknown_clauses == 1


def test_other_date_formats_and_id_formats() -> None:
    from .block import parse_dates

    got = [
        d for _, d in parse_dates("from March 1, 2026 to 31 Dec 2027 and 2026-06-01")
    ]
    assert got == [
        date(2026, 3, 1),
        date(2027, 12, 31),
        date(2026, 6, 1),
    ]  # in order of appearance
    known = Known(
        titles={"TIT-001", "TIT-002"}, series={"SER-9"}, contracts={"AG-1", "AG-2"}
    )
    m = parse_body(
        "AG-1",
        "§3.1",
        "Music in episodes 2-4 of series SER-9 is not cleared for FAST exhibition in IN.",
        REGIONS,
        known,
    )
    assert (m.scope_type, m.scope_series, m.scope_episodes) == (
        "episodes",
        "SER-9",
        [2, 3, 4],
    )
    t = parse_body(
        "AG-1",
        "§3.1",
        "Music in TIT-002 is not cleared for FAST exhibition.",
        REGIONS,
        known,
    )
    assert (t.scope_type, t.scope_titles) == ("titles", ["TIT-002"])
    head = re.match(
        r"^(?:(A(\d+)) )?(§\d+\.\d+)\s+(.*)$", "A1 §1.1 Clause §2.1 of AG-2 is deleted."
    )
    assert head
    c = parse_clause("AG-1", head, head.group(4), REGIONS, known)
    assert c.amend_base == "AG-2" and c.amend_target == "§2.1"


def test_a_grant_spread_over_three_clauses_is_read_as_parts() -> None:
    rights = parse_body(
        "C1",
        "§3.1",
        "Licensed rights. The Licensee may exploit the Titles under these rights only: FAST and AVOD.",
        REGIONS,
    )
    assert (rights.kind, rights.rights, rights.conditional, rights.ambiguous) == (
        "rights",
        ["FAST", "AVOD"],
        False,
        False,
    )
    cond = parse_body(
        "C1",
        "§3.1",
        "Rights. The Licensor grants the Licensee the following rights in the Titles: FAST, subject to the Licensor's prior written approval of each channel.",
        REGIONS,
    )
    assert cond.kind == "rights" and cond.conditional
    vague = parse_body(
        "C1",
        "§3.1",
        "Rights. The Licensee may offer the Titles free to viewers with advertising.",
        REGIONS,
    )
    assert vague.kind == "rights" and vague.ambiguous and vague.rights == []
    terr = parse_body(
        "C1",
        "§3.2",
        "Territory. The rights are granted for the South Asia region and GB.",
        REGIONS | {"Europe": ["GB"]},
    )
    assert terr.kind == "territory" and terr.codes == ["BD", "GB", "IN", "LK", "NP"]
    period = parse_body(
        "C1",
        "§4.1",
        "Licence period. The licence period begins on 2026-04-11; the end date is to be agreed between the parties.",
        REGIONS,
    )
    assert (period.kind, period.start, period.end) == (
        "period",
        date(2026, 4, 11),
        None,
    )
    until = parse_body(
        "C1",
        "§4.1",
        "Licence period. The Titles are licensed until 2026-04-11, from a start date to be confirmed by the Licensor.",
        REGIONS,
    )
    assert (until.start, until.end) == (None, date(2026, 4, 11))
    music_ok = parse_body(
        "C1",
        "§2.1",
        "Music. The Licensor warrants that all music in the Titles is cleared for the licensed rights.",
        REGIONS,
    )
    assert music_ok.kind == "other"
    definition = parse_body(
        "C1",
        "§1.2",
        '"Licence period" means the period during which the Licensee may exercise the rights, both dates included.',
        REGIONS,
    )
    assert definition.kind == "other"
    excl = parse_body(
        "C1",
        "§3.3",
        "Exclusions. Notwithstanding the licensed territory, the Licensee shall not exercise FAST rights in LK and NP.",
        REGIONS,
    )
    assert (
        excl.kind == "exclusion"
        and excl.codes == ["LK", "NP"]
        and excl.rights == ["FAST"]
    )
    music = parse_body(
        "C1",
        "§2.2",
        "Music. FAST exploitation of episodes 2 and 5 of series S9 is excluded because their music is not cleared.",
        REGIONS,
        Known(series={"S9"}),
    )
    assert (music.kind, music.scope_series, music.scope_episodes) == (
        "music",
        "S9",
        [2, 5],
    )


def test_oddly_worded_grants_are_unknown_to_the_rules_and_clear_once_a_model_reads_them() -> (
    None
):
    """The regional data words some grants so no pattern fits; the model path is what reads them."""
    import importlib.util
    import sys
    from datetime import date as d
    from pathlib import Path as P

    spec = importlib.util.spec_from_file_location(
        "cg_odd_test", P(__file__).resolve().parents[2] / "data" / "contracts_gen.py"
    )
    assert spec is not None and spec.loader is not None
    cg = importlib.util.module_from_spec(spec)
    sys.modules["cg_odd_test"] = cg  # its dataclasses need the module registered
    spec.loader.exec_module(cg)
    for template in cg.ODD_GRANT:
        text = template.format(terr="IN", start="2026-03-01", end="2027-03-01")
        clause = parse_body("C1", "§1.1", text, REGIONS)
        assert clause.kind == "unknown", text
    assert d(2026, 3, 1)  # the dates in the sentences are ordinary ISO dates
