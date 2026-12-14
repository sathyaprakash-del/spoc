"""rewrite_rights and enrich_titles: only date cases are rewritten, text and tables stay in step, and the log can undo it."""

import csv
from pathlib import Path

from data.enrich_titles import sentence  # noqa: E402
from data.rewrite_rights import main, restyle, short_themes  # noqa: E402


def _write(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_restyle_changes_a_date_written_either_way() -> None:
    assert (
        restyle("ends on 4 June 2026, inclusive", "2026-06-04", "2027-12-31")
        == "ends on 31 December 2027, inclusive"
    )
    assert restyle("ends 2026-06-04.", "2026-06-04", "2027-12-31") == "ends 2027-12-31."


def test_short_themes_are_those_with_fewer_than_24_cleared_hours() -> None:
    rows = [
        {"theme": "a", "status": "cleared", "duration_min": "1500"},
        {"theme": "b", "status": "cleared", "duration_min": "600"},
        {"theme": "b", "status": "not_cleared", "duration_min": "9999"},
    ]
    assert short_themes(rows) == {"b"}


def test_only_date_cases_are_rewritten_and_everything_changes_together(
    tmp_path: Path,
) -> None:
    src, out = tmp_path / "rights", tmp_path / "out"
    (src / "contracts").mkdir(parents=True)
    out.mkdir()
    for cid in ("C1", "C2"):
        (src / "contracts" / f"{cid}.md").write_text(
            "# x\n\n§1.1 The licence period starts on 1 March 2025 and ends on 4 June 2026, inclusive.\n",
            encoding="utf-8",
        )
    base = {
        "rights_holder": "H",
        "languages": "ta",
        "states": "IN-ALL",
        "media": "FAST",
        "exclusive": "no",
        "fast_allowed": "yes",
        "window_start": "2025-03-01",
        "window_end": "2026-06-04",
        "amends": "",
        "note": "",
    }
    _write(
        src / "contract_scope.csv",
        [
            {"contract_id": "C1", "case": "ended"} | base,
            {"contract_id": "C2", "case": "ott_exclusive"} | base,
        ],
    )
    _write(
        src / "rights_decisions.csv",
        [
            {
                "title_id": t,
                "territory": "IN",
                "rights": "not_cleared",
                "clause_refs": f"{c} §1.1",
                "reason": "no contract grants FAST for every launch-week day",
            }
            for t, c in (("T1", "C1"), ("T2", "C1"), ("T3", "C2"))
        ],
    )
    stage5 = [
        {
            "theme": "x",
            "status": "not_cleared",
            "duration_min": "100",
            "contract_ids": c,
        }
        for c in ("C1", "C2")
    ]
    _write(out / "FC1_theme_movies_stage5.csv", stage5)
    log = main("FC1", src, out)
    decisions = {
        r["title_id"]: r
        for r in csv.DictReader((src / "rights_decisions.csv").open(encoding="utf-8"))
    }
    assert [decisions[t]["rights"] for t in ("T1", "T2", "T3")] == [
        "cleared",
        "cleared",
        "not_cleared",
    ]  # the OTT-only contract stays blocked
    assert decisions["T1"]["rewritten"] == "yes" and decisions["T3"]["rewritten"] == ""
    scope = {
        r["contract_id"]: r
        for r in csv.DictReader((src / "contract_scope.csv").open(encoding="utf-8"))
    }
    assert (
        scope["C1"]["window_end"] == "2027-12-31"
        and scope["C1"]["case"] == "clear"
        and scope["C2"]["case"] == "ott_exclusive"
    )
    assert "ends on 31 December 2027" in (src / "contracts/C1.md").read_text(
        encoding="utf-8"
    ) and "4 June 2026" in (src / "contracts/C2.md").read_text(encoding="utf-8")
    assert {(r["kind"], r["id"]) for r in log} == {
        ("contract text", "C1"),
        ("contract", "C1"),
        ("decision", "T1"),
        ("decision", "T2"),
    }
    assert len(
        list(csv.DictReader((src / "rewrite_log.csv").open(encoding="utf-8")))
    ) == len(log)


def test_the_theme_sentence_holds_at_most_three_story_words() -> None:
    assert (
        sentence(["police", "inspector", "encounter", "custody"])
        == " The story turns on police, inspector, encounter."
    )
