"""Research question: how should rights be checked?

    make compare-rights DATA_DIR=data/out N=150

Three methods, scored on the same sample of rights-queue pairs against the answer key:

  rules   rules applied to fields extracted from the contract (the use case's blocks:
          parse_contracts + decide_rights, no model)
  search  find the relevant clauses (those naming the territory, its region, FAST, music or
          an amendment), then a model decides from only those clauses
  whole   a model reads the whole text of every contract that covers the title and decides

Reported per method: accuracy (three-way exact match, and with the clause refs the key
needs), wrongly cleared pairs separately (legal risk), cost, model calls and run time. The
sample is stratified so that every label and every case tag is represented. Writes
research/rights_comparison.md. Methods that need a model are skipped, and say so, when no
model is configured or the model cannot be called.

    --dry-prompts   print one prompt per model method and the cost estimate; calls nothing
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from contract.model import Model, ModelError, make_model
from contract.scoring import as_dicts, load_key
from usecase.run import ROOT, run_usecase

OUT = ROOT / "research" / "rights_comparison.md"

RULES_TEXT = """You decide whether a title may be streamed on a FAST channel (free ad-supported
streaming TV) in one territory on EVERY day of the launch week. Answer with one label:

cleared      the contracts grant FAST in the territory for every launch-week day.
not_cleared  a contract expressly excludes it (an exclusion or a music exception that covers
             this title overrides any grant), or no contract grants FAST in that territory for
             those days (window ended, window starts after the week begins, other territory,
             other rights such as AVOD or SVOD only).
unclear      only an ambiguous grant (the right is not named, such as "digital platforms"),
             contracts that conflict (two exclusive FAST grants from different rights holders),
             or a missing start or end date that the known date does not rule out.

How to read the contracts:
- A region name covers every territory_code that has that region in the territory list. An
  exclusion names territory codes and overrides a grant.
- Window dates are both included. The launch week has 7 days.
- Amendments (clauses labelled A<k> §n.m, in a contract whose heading says it amends another)
  apply in amendment-number order, only to the titles in their own Schedule A, and replace
  only the clauses they name. A deleted clause is gone. An added clause is in force.
- Music clauses can name only some episodes of a series: decide per episode.
- If a clause is unclear, answer unclear, never cleared.

For a cleared pair, clause_refs must list every clause that grants the territory, FAST and
the window, plus any amendment or music clause that changes them. A clause ref is
"<contract_id> §n.m", or "<contract_id> A<k> §n.m" for an amendment clause, using the id of the
file the clause is in. For other labels list the clauses that decide it."""


class Decision(BaseModel):
    rights: Literal["cleared", "not_cleared", "unclear"]
    clause_refs: list[str]
    reason: str


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class World:
    """The data a method may read: never the answer key."""

    def __init__(self, data: Path) -> None:
        self.data = data
        self.titles = {r["title_id"]: r for r in read_csv(data / "titles.csv")}
        self.regions = {
            r["territory_code"]: r["region"] for r in read_csv(data / "territories.csv")
        }
        self.contracts = {r["contract_id"]: r for r in read_csv(data / "contracts.csv")}
        self.links: dict[str, list[str]] = defaultdict(list)
        for r in read_csv(data / "title_contracts.csv"):
            self.links[r["title_id"]].append(r["contract_id"])
        meta = json.loads((data / "meta.json").read_text(encoding="utf-8"))
        as_of = date.fromisoformat(meta["as_of_date"])
        self.launch = (as_of + timedelta(days=7), as_of + timedelta(days=13))

    def text(self, contract_id: str) -> str:
        return (self.data / self.contracts[contract_id]["file"]).read_text(
            encoding="utf-8"
        )

    def header(self, title_id: str, terr: str) -> str:
        t = self.titles[title_id]
        series = (
            f", episode {t['episode_no']} of series {t['series_id']}"
            if t["series_id"]
            else ", a film"
        )
        same = sorted(c for c, r in self.regions.items() if r == self.regions[terr])
        return (
            f"Launch week: {self.launch[0]} to {self.launch[1]} (both included).\n"
            f"Territory: {terr} (region {self.regions[terr]}; the territories of that region are {', '.join(same)}).\n"
            f"Title: {title_id}{series}.\n"
            f"Region lists: "
            + "; ".join(
                f"{r}: {', '.join(sorted(c for c, x in self.regions.items() if x == r))}"
                for r in sorted(set(self.regions.values()))
            )
        )

    def contract_ids(self, title_id: str) -> list[str]:
        return sorted(self.links.get(title_id, []))


def whole_prompt(world: World, title_id: str, terr: str) -> str:
    parts = [world.header(title_id, terr), ""]
    for cid in world.contract_ids(title_id):
        parts += [f"=== contract file {cid} ===", world.text(cid), ""]
    if not world.contract_ids(title_id):
        parts.append("No contract covers this title.")
    return "\n".join(parts)


def relevant_clauses(
    text: str, terr: str, region: str, title: dict[str, str]
) -> tuple[list[str], list[str]]:
    """Search step: the clauses worth reading, and the title ids in Schedule A that matter."""
    body = text.split("## Clauses", 1)[-1]
    clauses_part = re.split(r"^#*\s*Schedule A\b", body, maxsplit=1, flags=re.M | re.I)[
        0
    ]
    clauses = [
        c.strip()
        for c in re.split(r"\n\s*\n", clauses_part)
        if re.match(r"\s*(A\d+ )?§\d", c)
    ]
    needles = [
        rf"\b{re.escape(terr)}\b",
        re.escape(region),
        r"\bFAST\b",
        r"music",
        r"\bepisode",
        r"\btitles?:",
    ]
    keep = [
        c
        for c in clauses
        if re.match(r"\s*A\d+ ", c) or any(re.search(n, c, re.I) for n in needles)
    ]
    listed = title["title_id"] in text
    return keep, [title["title_id"]] if listed else []


def search_prompt(world: World, title_id: str, terr: str) -> str:
    t = world.titles[title_id]
    parts = [
        world.header(title_id, terr),
        "",
        "Only the clauses that may matter are shown (clauses that name the territory or region, FAST, music, episodes, or are amendments).",
    ]
    for cid in world.contract_ids(title_id):
        text = world.text(cid)
        keep, listed = relevant_clauses(text, terr, world.regions[terr], t)
        heading = text.splitlines()[0] if text else ""
        amends = world.contracts[cid]["amends"]
        parts += [
            "",
            f"=== contract file {cid} === {heading}"
            + (f" [amends {amends}]" if amends else ""),
        ]
        parts += [f"Rights holder: {world.contracts[cid]['rights_holder']}"]
        parts += keep or ["(no relevant clause)"]
        parts += [
            f"Title {title_id} is {'listed' if listed else 'NOT listed'} in this file's Schedule A."
        ]
    if not world.contract_ids(title_id):
        parts.append("No contract covers this title.")
    return "\n".join(parts)


def ask(model: Model, prompt: str, purpose: str) -> Decision:
    return model.complete(
        [
            {"role": "system", "content": RULES_TEXT},
            {"role": "user", "content": prompt},
        ],
        schema=Decision,
        max_tokens=4000,
        purpose=purpose,
    ).parsed


def sample_pairs(
    key_rights: list[dict[str, Any]], n: int, seed: int
) -> list[dict[str, Any]]:
    """A stratified sample: every case tag and every label is represented."""
    rng = random.Random(seed)
    strata: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for k in key_rights:
        strata[(k["expected_rights"], (k["tags"] or ["untagged"])[0])].append(k)
    for items in strata.values():
        rng.shuffle(items)
    out: list[dict[str, Any]] = []
    while len(out) < n and any(strata.values()):
        for items in list(strata.values()):
            if items and len(out) < n:
                out.append(items.pop())
    return out


def score(
    sample: list[dict[str, Any]], got: dict[tuple[str, str], dict[str, Any]]
) -> dict[str, Any]:
    right = refs_right = wrongly = answered = 0
    for k in sample:
        r = got.get((k["title_id"], k["territory"]))
        if r is None:
            continue
        answered += 1
        ok = r["rights"] == k["expected_rights"]
        refs_ok = ok and (
            k["expected_rights"] != "cleared"
            or set(k["clause_refs"]) <= set(r["clause_refs"])
        )
        right += ok
        refs_right += refs_ok
        wrongly += r["rights"] == "cleared" and k["expected_rights"] != "cleared"
    n = len(sample)
    return {
        "n": n,
        "answered": answered,
        "right": right,
        "right_with_refs": refs_right,
        "wrongly_cleared": wrongly,
    }


def run_model_method(
    name: str,
    build: Any,
    model: Model,
    world: World,
    sample: list[dict[str, Any]],
    workers: int = 6,
) -> tuple[dict[tuple[str, str], dict[str, Any]], float, int, int, str]:
    """Ask the model about every pair, `workers` at a time. Failures are counted, not fatal."""
    got: dict[tuple[str, str], dict[str, Any]] = {}
    start = time.perf_counter()
    calls_before = len(model.calls)
    errors: list[str] = []

    def one(k: dict[str, Any]) -> tuple[tuple[str, str], dict[str, Any] | None]:
        pair = (k["title_id"], k["territory"])
        try:
            d = ask(model, build(world, *pair), f"{name} {pair[0]} {pair[1]}")
        except ModelError as exc:
            errors.append(str(exc)[:200])
            return pair, None
        return pair, {"rights": d.rights, "clause_refs": d.clause_refs}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for pair, result in pool.map(one, sample):
            if result is not None:
                got[pair] = result
    return (
        got,
        time.perf_counter() - start,
        len(model.calls) - calls_before,
        len(errors),
        errors[-1] if errors else "",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data" / "out")
    parser.add_argument("--n", type=int, default=150)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--methods", default="rules,search,whole")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument(
        "--workers", type=int, default=6, help="model calls in parallel"
    )
    parser.add_argument("--dry-prompts", action="store_true")
    args = parser.parse_args()
    data = args.data_dir.resolve()
    world = World(data)
    key = load_key(data)  # research code, not a block: scoring needs the key
    sample = sample_pairs(key.records["rights"], args.n, args.seed)
    methods = args.methods.split(",")

    if args.dry_prompts:
        k = next(s for s in sample if s["tags"] and s["expected_rights"] == "cleared")
        for name, build in (("search", search_prompt), ("whole", whole_prompt)):
            prompt = build(world, k["title_id"], k["territory"])
            print(
                f"--- {name}: {len(prompt)} chars (about {len(prompt) // 4} tokens)\n{prompt[:1800]}\n"
            )
        return

    lines = [
        "# Rights check: three methods compared",
        "",
        f"- Data: `{data}`, seed {key.seed}; sample of {len(sample)} rights-queue pairs (stratified by label and case tag, sample seed {args.seed})",
        f"- Generated: {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        "",
        "| Method | Answered | Right (3-way) | Right with clause refs | Wrongly cleared | Cost USD | Model calls | Seconds |",
        "|---|---|---|---|---|---|---|---|",
    ]
    notes: list[str] = []
    n = len(sample)

    def row(name: str, s: dict[str, Any], cost: float, calls: int, secs: float) -> str:
        if s["answered"] == 0:
            return (
                f"| {name} | not run | - | - | - | {cost:.2f} | {calls} | {secs:.0f} |"
            )
        return (
            f"| {name} | {s['answered']}/{n} | {s['right'] / n:.1%} | {s['right_with_refs'] / n:.1%} | "
            f"{s['wrongly_cleared']} | {cost:.2f} | {calls} | {secs:.0f} |"
        )

    if "rules" in methods:
        t0 = time.perf_counter()
        out = ROOT / "research" / "_rules_results.json"
        run_usecase(ROOT / "usecase" / "usecase.yaml", data_dir=data, unattended=True, results_out=out,
                    write_record=False, model=None, log=lambda _l: None)  # fmt: skip
        rules = {
            (r["title_id"], r["territory"]): r
            for r in as_dicts(json.loads(out.read_text())["records"]["rights"])
        }
        out.unlink()
        lines.append(
            row(
                "rules over extracted fields",
                score(sample, rules),
                0.0,
                0,
                time.perf_counter() - t0,
            )
        )

    if {"search", "whole"} & set(methods):
        try:
            model = make_model()
        except ModelError as exc:
            model = None
            notes.append(f"No model: {exc}")
        if model is None:
            notes.append(
                "search and whole were not run: no model is configured (set MODEL_PROVIDER in .env)."
            )
        else:
            for name, build in (("search", search_prompt), ("whole", whole_prompt)):
                if name not in methods:
                    continue
                label = (
                    "search for clauses, then model decides"
                    if name == "search"
                    else "model reads the whole contract"
                )
                got, secs, calls, failures, stopped = run_model_method(
                    name, build, model, world, sample
                )
                cost = sum(
                    c.cost_usd for c in model.calls if c.purpose.startswith(name)
                )
                lines.append(row(label, score(sample, got), cost, calls, secs))
                if failures:
                    notes.append(
                        f"{name}: {failures} failed calls; last error: {stopped}"
                    )
    lines += ["", *[f"- {x}" for x in notes]]
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
