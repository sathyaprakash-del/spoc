"""With and without: the measured effect of each technique the use case claims.

    make ablations DATA_DIR=data/out

Runs the use case unattended (no model) on DATA_DIR with one technique switched off at a time,
and scores each run with the statement's pass test (research/eval.py). Writes
research/ablations.md. Add a row to TECHNIQUES for every technique you claim.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any

from contract.scoring import load_key
from research.eval import (
    pair_channels,
    read_csv,
    score_rights,
)  # noqa: F401
from usecase.run import ROOT, run_usecase

USECASE = ROOT / "usecase" / "usecase.yaml"

# name -> (what is switched off, overrides {step id: {setting: value}})
TECHNIQUES: dict[str, tuple[str, dict[str, dict[str, Any]]]] = {
    "all techniques": ("nothing", {}),
    "genre from the synopsis": (
        "the catalogue genre is used instead",
        {"genres": {"method": "catalogue"}, "channels": {"genre_source": "catalogue"}},
    ),
    "trend weeks up to as_of_date": (
        "trend and ad weeks after as_of_date are used",
        {"kpis": {"ignore_future_weeks": False}},
    ),
    "24-hour schedule check": (
        "go whenever revenue beats cost",
        {"forecast": {"require_schedule": False}},
    ),
    "citing amendment clauses": (
        "amendment clauses are not cited",
        {"rights": {"cite_amendment_changes": False}},
    ),
}


def run_once(data: Path, overrides: dict[str, dict[str, Any]]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "results.json"
        run_usecase(USECASE, data_dir=data, unattended=True, results_out=out, write_record=False,
                    model=None, overrides=overrides, log=lambda _l: None)  # fmt: skip
        got = json.loads(out.read_text(encoding="utf-8"))["records"]
    key = load_key(data).records
    titles = {r["title_id"]: r for r in read_csv(data / "titles.csv")}
    rs = score_rights(key["rights"], got["rights"])
    pairing = pair_channels(key["themes"], got["channels"], key, titles)
    go_real = sum(
        p["decision"] == "go"
        for p in pairing
        if p["theme"]["expected_decision"] == "go"
    )
    go_trap = sum(
        p["decision"] == "go"
        for p in pairing
        if p["theme"]["expected_decision"] == "no_go"
    )
    shares = [p["share"] for p in pairing if p["channel"]]
    exact = 0.0
    for p in pairing:
        if p["channel"] and p["theme"]["expected_decision"] == "go":
            members = p["members"]
            cleared = {
                k["title_id"]
                for k in key["rights"]
                if k["territory"] == p["theme"]["territory"]
                and k["expected_rights"] == "cleared"
            }
            want = members & cleared
            exact += len(set(p["channel"]["title_ids"]) & want) / max(1, len(want))
    n_real = max(1, sum(1 for p in pairing if p["theme"]["expected_decision"] == "go"))
    return {
        "right": rs["right"] / rs["n"],
        "wrongly_cleared": len(rs["wrongly_cleared"]),
        "refs_missed": rs["refs_missed"],
        "go_real": go_real,
        "go_trap": go_trap,
        "share": sum(shares) / max(1, len(shares)),
        "recall": exact / n_real,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, nargs="+", default=[ROOT / "data" / "out"]
    )
    parser.add_argument("--out", type=Path, default=ROOT / "research" / "ablations.md")
    args = parser.parse_args()
    lines = ["# Techniques with and without", ""]
    for data in args.data_dir:
        lines += [
            f"## `{data}`",
            "",
            "| Technique switched off | Off means | Rights right | Cleared missing a key clause | Wrongly cleared | Real themes go (of 6) | Traps go (of 3) | Channel titles in theme | Theme titles found |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for name, (off, overrides) in TECHNIQUES.items():
            m = run_once(data.resolve(), overrides)
            label = name if not overrides else f"without {name}"
            lines.append(
                f"| {label} | {off} | {m['right']:.1%} | {m['refs_missed']} | {m['wrongly_cleared']} | {m['go_real']} | {m['go_trap']} | {m['share']:.1%} | {m['recall']:.1%} |"
            )
        lines.append("")
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
