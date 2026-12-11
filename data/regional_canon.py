"""Turn the regional lists (data/out/constant/regional) into the 11 canonical files, in the old format.

    make regional-build                    # writes the archive into data/out/constant/
    uv run python data/regional_canon.py --lists data/out/constant/regional --out data/out --seed 42

In:  titles_regional.csv, rights_holders.csv, contract_scope.csv, title_rights_scope.csv   (see data/regional.py)
Out: titles.csv, contracts.csv, contracts/C####.md, title_contracts.csv, rights_queue.csv, viewing_monthly.csv,
     ad_demand_weekly.csv, costs.csv, territories.csv, meta.json, _key/answer_key.json  (same columns as always)
     plus the regional lists copied beside them (titles_regional.csv, ...) for the state and language rule.

The contract text is made with the same structured clauses and renderer as the old generator (data/contracts_gen.py),
and the answer key comes from the same oracle, so the labels mean what they always meant:
- a state or language limit is written as a plain clause. The oracle ignores it: such a contract is `cleared` for India,
  and the states are recorded in contract_scope.csv for the state rule;
- titles of a language a contract does not cover are left out of its Schedule A (no grant, so not cleared);
- an OTT-only contract grants SVOD, not FAST.

topics.csv, trends_weekly.csv and events.csv are not made here: they come from the live trends (make build-out).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import contracts_gen as cg  # noqa: E402

LANGUAGE_NAME = {
    "ta": "Tamil",
    "te": "Telugu",
    "ml": "Malayalam",
    "kn": "Kannada",
    "hi": "Hindi",
}
STATE_NAME = {
    "IN-TN": "Tamil Nadu", "IN-PY": "Puducherry", "IN-AP": "Andhra Pradesh", "IN-TG": "Telangana", "IN-KL": "Kerala",
    "IN-KA": "Karnataka", "IN-MH": "Maharashtra", "IN-UP": "Uttar Pradesh", "IN-DL": "Delhi",
}  # fmt: skip
GENRES = [
    "action",
    "animation",
    "comedy",
    "crime",
    "documentary",
    "drama",
    "family",
    "horror",
    "music",
    "sci-fi",
    "war",
    "western",
]
REGIONS = {
    "South Asia": ["IN"]
}  # India only: language and state are attributes of titles and contracts, not territories
TERRITORIES = [c for codes in REGIONS.values() for c in codes]
LANGUAGE_POPULARITY = {"ta": 1.2, "te": 1.2, "ml": 0.8, "kn": 0.8, "hi": 1.5}
BASE_VIEWING = 9000.0
GENERAL = [
    "Payment terms are set out in the commercial schedule that accompanies this agreement.",
    "This agreement is governed by the laws of India and the courts of Chennai have exclusive jurisdiction.",
    "The Licensee shall credit the Licensor on every exhibition of the Titles.",
]


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def months_before(as_of: date) -> list[str]:
    first, out = date(as_of.year, as_of.month, 1), []
    y, m = first.year, first.month
    for _ in range(12):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        out.append(f"{y}-{m:02d}")
    return sorted(out)


def weeks_before(as_of: date) -> list[date]:
    latest = as_of - timedelta(days=as_of.weekday())
    return [latest - timedelta(weeks=k) for k in range(51, -1, -1)]


def build_contracts(
    rng: random.Random,
    scope_rows: list[dict[str, str]],
    links: dict[str, list[str]],
    titles: dict[str, dict[str, str]],
    holders: list[str],
    as_of: date,
) -> list[cg.Contract]:
    """Structured contracts from contract_scope.csv; the text is rendered later."""
    ls, le = as_of + timedelta(days=7), as_of + timedelta(days=13)
    out: dict[str, cg.Contract] = {}
    pending: list[dict[str, str]] = []
    for i, row in enumerate(scope_rows):
        languages = row["languages"].split("|")
        covered = [
            t
            for t in links.get(row["contract_id"], [])
            if titles[t]["language"] in languages
        ]
        holder = row["rights_holder"]
        if row["case"] == "conflict_other":  # the second holder of the same titles
            holder = rng.choice([h for h in holders if h != holder])
        c = cg.Contract(
            key=i,
            holder=holder,
            titles=sorted(covered),
            cid=row["contract_id"],
            date_style=rng.choice([0, 1]),
            signed=as_of - timedelta(days=rng.randint(60, 900)),
        )
        if row["case"] == "amendment":
            pending.append(row)
            continue
        out[row["contract_id"]] = c
        start = date.fromisoformat(row["window_start"])
        end = date.fromisoformat(row["window_end"]) if row["window_end"] else None
        case = row["case"]
        spec = {"codes": ["IN"]}
        if case == "ott_exclusive":
            c.add(1, cg.grant(["SVOD"], spec, start, end, exclusive=True))
        elif case == "worded_oddly":
            c.add(1, cg.grant(["FAST"], spec, start, end, odd=True))
        elif case == "conflict":
            c.add(
                1,
                cg.grant(
                    ["FAST"],
                    spec,
                    min(start, ls - timedelta(days=30)),
                    max(end or le, le + timedelta(days=30)),
                    exclusive=True,
                ),
            )
        elif case == "conflict_other":
            c.add(
                1,
                cg.grant(
                    ["FAST"],
                    spec,
                    ls - timedelta(days=10),
                    le + timedelta(days=40),
                    exclusive=True,
                ),
            )
        else:
            rights = (
                ["FAST", "AVOD"]
                if "AVOD" in row["media"] and rng.random() < 0.5
                else ["FAST"]
            )
            c.add(
                1,
                cg.grant(
                    rights,
                    spec,
                    start,
                    end,
                    exclusive=row["exclusive"] == "yes"
                    and case in ("clear", "state_limited", "language_limited"),
                ),
            )
        if case == "state_limited":
            names = [STATE_NAME[s] for s in row["states"].split("|")]
            c.add(
                4,
                cg.general(
                    f"Exploitation under this agreement is restricted to the {'State' if len(names) == 1 else 'States'} of {' and '.join(names)}."
                ),
            )
        if case == "language_limited":
            c.add(
                4,
                cg.general(
                    f"Rights are granted only for the {LANGUAGE_NAME[languages[0]]} language version of each Title."
                ),
            )
        c.add(4, cg.general(rng.choice(GENERAL)))
    for row in (
        pending
    ):  # amendments: each replaces the window of the first grant of its base contract
        base = out[row["amends"]]
        c = cg.Contract(
            key=len(out),
            holder=base.holder,
            amends=base,
            k=1,
            titles=list(base.titles),
            cid=row["contract_id"],
            date_style=rng.choice([0, 1]),
            signed=as_of - timedelta(days=rng.randint(10, 50)),
        )
        c.add(
            1,
            cg.amend_replace(
                base.clauses[0]["label"],
                cg.grant(
                    ["FAST"],
                    {"codes": ["IN"]},
                    date.fromisoformat(row["window_start"]),
                    date.fromisoformat(row["window_end"]),
                ),
            ),
        )
        out[row["contract_id"]] = c
    return [out[r["contract_id"]] for r in scope_rows]


AS_OF = date(
    2026, 12, 6
)  # the dataset's clock when none is given: a Sunday; the launch week is the one after
COSTS = {
    "impressions_per_viewing_hour": 12,
    "ad_minutes_per_hour": 6,
    "prep_cost_per_hour_cold": 1800,
    "prep_cost_per_hour_warm": 900,
    "stream_cost_per_channel_day": 12000,
}


def ensure_base(out: Path, seed: int, as_of: date) -> None:
    """meta.json and costs.csv: the dataset's clock and cost assumptions. Written only when missing, so a rebuild
    keeps the clock (and the live part of meta.json) the data already has."""
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "meta.json").is_file():
        meta = {
            "statement": 7,
            "seed": seed,
            "as_of_date": as_of.isoformat(),
            "params": {
                "launch_offset_days": 7,
                "launch_days": 7,
                "currency": "INR",
                "genres": GENRES,
                "schema_version": 1,
            },
        }
        (out / "meta.json").write_text(
            json.dumps(meta, indent=2) + "\n", encoding="utf-8"
        )
    if not (out / "constant" / "costs.csv").is_file():
        write(
            out / "constant" / "costs.csv",
            ["key", "value"],
            [{"key": k, "value": v} for k, v in COSTS.items()],
        )


def build(
    lists: Path,
    out: Path,
    seed: int,
    base_files: Path | None = None,
    as_of: date = AS_OF,
) -> dict[str, int]:
    rng = random.Random(seed)
    base = base_files or out
    ensure_base(base, seed, as_of)
    const = (
        out / "constant"
    )  # the archive does not change between runs: it lives apart from the trend files
    const.mkdir(parents=True, exist_ok=True)
    meta = json.loads((base / "meta.json").read_text(encoding="utf-8"))
    as_of = date.fromisoformat(meta["as_of_date"])
    ls, le = (
        as_of + timedelta(days=int(meta["params"]["launch_offset_days"])),
        as_of
        + timedelta(
            days=int(meta["params"]["launch_offset_days"])
            + int(meta["params"]["launch_days"])
            - 1
        ),
    )
    titles_r = read(lists / "titles_regional.csv")
    titles = {t["title_id"]: t for t in titles_r}
    scope_rows = read(lists / "contract_scope.csv")
    holders = [h["rights_holder"] for h in read(lists / "rights_holders.csv")]
    links: dict[str, list[str]] = {}
    for s in read(lists / "title_rights_scope.csv"):
        links.setdefault(s["contract_id"], []).append(s["title_id"])

    # catalogue genre: about 9% of the labels are wrong, as in any real catalogue; the true genre is kept in the key
    catalogue = {
        tid: (
            rng.choice([g for g in GENRES if g != t["genre"]])
            if rng.random() < 0.09
            else t["genre"]
        )
        for tid, t in titles.items()
    }

    contracts = build_contracts(rng, scope_rows, links, titles, holders, as_of)
    (const / "contracts").mkdir(parents=True, exist_ok=True)
    for old in (const / "contracts").glob("*.md"):
        old.unlink()
    for c in contracts:
        (const / "contracts" / f"{c.cid}.md").write_text(
            cg.render_contract(rng, c), encoding="utf-8"
        )

    write(const / "titles.csv", ["title_id", "series_id", "episode_no", "kind", "year", "genre", "cast", "duration_min", "synopsis", "storage_tier"],
          [{"title_id": t["title_id"], "series_id": t["series_id"], "episode_no": t["episode_no"], "kind": t["kind"], "year": t["release_year"], "genre": catalogue[t["title_id"]], "cast": t["cast"], "duration_min": t["duration_min"], "synopsis": t["synopsis"], "storage_tier": t["storage_tier"]} for t in sorted(titles_r, key=lambda r: r["title_id"])])  # fmt: skip
    write(const / "contracts.csv", ["contract_id", "rights_holder", "file", "amends"],
          [{"contract_id": c.cid, "rights_holder": c.holder, "file": f"contracts/{c.cid}.md", "amends": c.amends.cid if c.amends else ""} for c in contracts])  # fmt: skip
    title_contracts = sorted({(t, c.cid) for c in contracts for t in c.titles})
    write(
        const / "title_contracts.csv",
        ["title_id", "contract_id"],
        [{"title_id": t, "contract_id": c} for t, c in title_contracts],
    )
    write(
        const / "rights_queue.csv",
        ["title_id", "territory"],
        [{"title_id": t, "territory": "IN"} for t in sorted(titles)],
    )

    # viewing: India only, 12 months, a few missing months
    months = months_before(as_of)
    viewing = []
    for tid in sorted(titles):
        t = titles[tid]
        base_hours = (
            BASE_VIEWING
            * LANGUAGE_POPULARITY[t["language"]]
            * math.exp(rng.gauss(0, 0.55))
        )
        for m in months:
            if rng.random() < 0.06:
                continue
            viewing.append(
                {
                    "title_id": tid,
                    "genre": catalogue[tid],
                    "territory": "IN",
                    "month": m,
                    "viewing_hours": f"{base_hours * rng.uniform(0.8, 1.2):.1f}",
                }
            )
    write(
        const / "viewing_monthly.csv",
        ["title_id", "genre", "territory", "month", "viewing_hours"],
        viewing,
    )

    # ad demand: every genre x territory x week (the validator needs the whole grid); India is the only territory
    weeks = weeks_before(as_of)
    ads = []
    for g in GENRES:
        for terr in TERRITORIES:
            fill, cpm = (
                (rng.uniform(0.55, 0.88), rng.uniform(150, 320))
                if terr == "IN"
                else (0.6, 150.0)
            )
            for w in weeks:
                if terr == "IN":
                    fill = min(0.97, max(0.2, fill + rng.uniform(-0.03, 0.03)))
                    cpm = max(60.0, cpm * rng.uniform(0.95, 1.05))
                ads.append(
                    {
                        "genre": g,
                        "territory": terr,
                        "week": w.isoformat(),
                        "fill_rate": f"{fill:.2f}",
                        "cpm": f"{cpm:.2f}",
                    }
                )
    write(
        const / "ad_demand_weekly.csv",
        ["genre", "territory", "week", "fill_rate", "cpm"],
        ads,
    )

    # one territory: India. A language or a state is an attribute of a title or a contract, not a territory.
    write(
        const / "territories.csv",
        ["territory_code", "region"],
        [
            {"territory_code": c, "region": r}
            for r, codes in REGIONS.items()
            for c in codes
        ],
    )

    # the answer key, from the same oracle the old generator used
    tags_by_case = {"later": "window_later", "ended": "window_ended", "amended_base": "amendment", "amendment": "amendment", "missing_date": "missing_date", "conflict": "conflict", "conflict_other": "conflict", "ott_exclusive": "ott_exclusive", "worded_oddly": "worded_oddly", "state_limited": "state_limited", "language_limited": "language_limited"}  # fmt: skip
    case_of = {r["contract_id"]: r["case"] for r in scope_rows}
    by_title: dict[str, list[cg.Contract]] = {}
    for c in contracts:
        for t in c.titles:
            by_title.setdefault(t, []).append(c)
    key_rights = []
    for tid in sorted(titles):
        cs = by_title.get(tid, [])
        t = titles[tid]
        td = {
            "title_id": tid,
            "series_id": t["series_id"],
            "episode_no": int(t["episode_no"]) if t["episode_no"] else None,
            "kind": t["kind"],
            "genre": t["genre"],
        }
        if cs:
            label, refs, _why = cg.evaluate(td, "IN", cs, REGIONS, ls, le)
        else:
            label, refs = (
                "not_cleared",
                [],
            )  # no contract lists it (a language the contract does not cover)
        tags = sorted(
            {tags_by_case[case_of[c.cid]] for c in cs if case_of[c.cid] in tags_by_case}
            | ({"language_not_covered"} if not cs else set())
        )
        key_rights.append(
            {
                "title_id": tid,
                "territory": "IN",
                "expected_rights": label,
                "clause_refs": refs,
                "tags": tags,
            }
        )
    key = {
        "statement": 7,
        "seed": seed,
        "records": {
            "rights": key_rights,
            "themes": [],
            "titles": [
                {"title_id": tid, "true_genre": t["genre"]}
                for tid, t in sorted(titles.items())
            ],
        },
    }
    (const / "_key").mkdir(exist_ok=True)
    (const / "_key" / "answer_key.json").write_text(
        json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    # the regional lists, beside the canonical files (the state and language rule reads them)
    for name in (
        "titles_regional.csv",
        "rights_holders.csv",
        "contract_scope.csv",
        "title_rights_scope.csv",
    ):
        shutil.copyfile(lists / name, const / name)
    labels = {x["expected_rights"] for x in key_rights}
    return {
        "titles": len(titles),
        "contracts": len(contracts),
        "title_contracts": len(title_contracts),
        "viewing_rows": len(viewing),
        "ad_rows": len(ads),
        "labels": len(labels),
    }


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--lists", type=Path, default=Path("data/out/constant/regional"))
    ap.add_argument("--out", type=Path, default=Path("data/out"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--as-of",
        type=date.fromisoformat,
        default=AS_OF,
        help="the dataset's clock, used only if data has no meta.json yet",
    )
    args = ap.parse_args()
    for k, v in build(args.lists, args.out, args.seed, as_of=args.as_of).items():
        print(f"  {k:16} {v:>8,}")
    print(f"wrote the canonical archive into {args.out}")


if __name__ == "__main__":
    main()
