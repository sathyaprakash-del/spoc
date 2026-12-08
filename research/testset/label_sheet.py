"""Make the sheet for the blind hand-labelled set: 100 rights-queue pairs to label by hand.

    make labelsheet DATA_DIR=data/out N=100

The sheet lists each pair with the contract files that cover the title (and the amendments
to them). It never reads the answer key. A person opens those files, decides cleared,
not_cleared or unclear for FAST in the territory on every day of the launch week, and fills
the `label` column (and `clause_refs`, `|` separated, for cleared pairs). Do not look at
_key/ until you are done. Then run `make labelcheck` to see how often you and the generator
disagree.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, default=HERE.parent.parent / "data" / "out"
    )
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, default=HERE / "labelling_sheet.csv")
    args = parser.parse_args()
    data = args.data_dir

    def rows(name: str) -> list[dict[str, str]]:
        with (data / name).open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    queue = rows("rights_queue.csv")
    base = {r["contract_id"]: r for r in rows("contracts.csv")}
    links: dict[str, list[str]] = {}
    for r in rows("title_contracts.csv"):
        links.setdefault(r["title_id"], []).append(r["contract_id"])
    meta = json.loads((data / "meta.json").read_text(encoding="utf-8"))
    as_of = date.fromisoformat(meta["as_of_date"])
    rng = random.Random(args.seed)
    picked = rng.sample(queue, min(args.n, len(queue)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "pair_id",
                "title_id",
                "territory",
                "launch_week",
                "contract_files",
                "label",
                "clause_refs",
                "notes",
            ]
        )
        for i, r in enumerate(picked, start=1):
            files = [base[c]["file"] for c in sorted(links.get(r["title_id"], []))]
            week = f"{as_of + timedelta(days=7)} to {as_of + timedelta(days=13)}"
            w.writerow(
                [
                    f"P{i:03d}",
                    r["title_id"],
                    r["territory"],
                    week,
                    " ; ".join(files),
                    "",
                    "",
                    "",
                ]
            )
    print(
        f"wrote {args.out}: {len(picked)} pairs. Fill the label column from the contracts, then `make labelcheck`."
    )


if __name__ == "__main__":
    main()
