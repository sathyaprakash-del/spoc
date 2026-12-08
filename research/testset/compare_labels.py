"""Compare the hand labels with the generator's answer key and report the disagreement rate.

    make labelcheck DATA_DIR=data/out

Reads research/testset/labelling_sheet.csv (filled in by a person, blind) and the answer key.
Writes research/testset/disagreements.md: the rate, and every disagreement with the key's
label and clauses so you can decide who is wrong. Where the generator is wrong, fix the
generator (data/generate.py or data/contracts_gen.py), never the key by hand.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
LABELS = {"cleared", "not_cleared", "unclear"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, default=HERE.parent.parent / "data" / "out"
    )
    parser.add_argument("--sheet", type=Path, default=HERE / "labelling_sheet.csv")
    parser.add_argument("--out", type=Path, default=HERE / "disagreements.md")
    args = parser.parse_args()
    key = json.loads(
        (args.data_dir / "_key" / "answer_key.json").read_text(encoding="utf-8")
    )
    truth = {(r["title_id"], r["territory"]): r for r in key["records"]["rights"]}
    with args.sheet.open(encoding="utf-8", newline="") as f:
        sheet = list(csv.DictReader(f))
    labelled = [r for r in sheet if r["label"].strip()]
    bad_values = [r["pair_id"] for r in labelled if r["label"].strip() not in LABELS]
    if bad_values:
        raise SystemExit(f"labels must be one of {sorted(LABELS)}; check {bad_values}")
    diffs = []
    ref_misses = 0
    confusion: Counter[tuple[str, str]] = Counter()
    for r in labelled:
        k = truth[(r["title_id"], r["territory"])]
        mine = r["label"].strip()
        confusion[(mine, k["expected_rights"])] += 1
        if mine != k["expected_rights"]:
            diffs.append((r, k))
        elif mine == "cleared":
            given = {x.strip() for x in r["clause_refs"].split("|") if x.strip()}
            if given and not set(k["clause_refs"]) <= given:
                ref_misses += 1
    n = len(labelled)
    lines = [
        "# Hand-labelled set: disagreement with the generator",
        "",
        f"- Labelled pairs: {n} of {len(sheet)}",
        f"- Disagreements on the label: {len(diffs)} ({len(diffs) / n:.1%})"
        if n
        else "- Nothing labelled yet",
        f"- Cleared pairs where your clause refs miss a key clause: {ref_misses}",
        "",
        "| You \\ Generator | cleared | not_cleared | unclear |",
        "|---|---|---|---|",
    ]
    for mine in sorted(LABELS):
        lines.append(
            f"| {mine} | "
            + " | ".join(
                str(confusion[(mine, g)]) for g in ("cleared", "not_cleared", "unclear")
            )
            + " |"
        )
    if diffs:
        lines += [
            "",
            "## Disagreements (decide who is wrong, then fix the generator if it is)",
            "",
        ]
        for r, k in diffs:
            lines.append(
                f"- {r['pair_id']} {r['title_id']} {r['territory']}: you {r['label']}, key {k['expected_rights']} "
                f"(key refs {', '.join(k['clause_refs']) or '-'}; tags {', '.join(k['tags']) or '-'}); files {r['contract_files']}; notes: {r['notes'] or '-'}"
            )
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    print("\n".join(lines[:6]))


if __name__ == "__main__":
    main()
