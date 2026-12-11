"""Run the use case unattended, write results.json, score it, write scorecard.md.

    make eval DATA_DIR=data/out     runs: python -m research.eval --data-dir data/out

1. Runs usecase/usecase.yaml unattended on DATA_DIR: a dry run, approval steps
   recorded as "pending approval", no input, no outbox writes. The runner writes
   research/results.json from the `results:` mapping in usecase.yaml.
2. Scores results.json against DATA_DIR/_key/answer_key.json and writes
   research/scorecard.md with the statement's pass test and the cases that went wrong.

The pass test follows statement 7:
  - at least 95% of rights-queue pairs right (three-way exact match; a cleared decision
    counts only if its clause_refs include every clause in the key)
  - zero wrongly cleared pairs among the trap themes' titles and the tagged pairs
  - at least 5 of the 6 opportunities get a go, and none of the 3 traps does
  - every schedule follows the schedule rules

Exits with code 1 when the run failed (missing data dir, or a failed step). A failed step
still leaves a results.json marked "complete": false. Without a key it writes the
results only.
"""

from __future__ import annotations

import argparse
import csv
import math
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from contract.layout import find
from contract.scoring import (
    accuracy,
    as_dicts,
    evidence_rate,
    join,
    key_path,
    load_key,
    load_results,
)
from usecase.run import ROOT, run_usecase

USECASE = ROOT / "usecase" / "usecase.yaml"
RESULTS = ROOT / "research" / "results.json"
SCORECARD = ROOT / "research" / "scorecard.md"

# Id fields per record type, from the statement's answer key. `rights` is paired on
# (title_id, territory); `titles` on title_id. `themes` are paired with channels by the
# rule in the pass test, below.
ID_FIELDS: dict[str, list[str]] = {
    "rights": ["title_id", "territory"],
    "titles": ["title_id"],
}
LABELS = ("cleared", "not_cleared", "unclear")
MAX_LISTED = 25


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# --- the pass test -----------------------------------------------------------------------


def score_rights(
    key_rights: list[dict[str, Any]], got: list[dict[str, Any]]
) -> dict[str, Any]:
    by_id = {(r["title_id"], r["territory"]): r for r in got}
    right = 0
    refs_missed = 0
    wrong: list[dict[str, Any]] = []
    confusion: Counter[tuple[str, str]] = Counter()
    wrongly_cleared: set[tuple[str, str]] = set()
    per_tag: dict[str, Counter[str]] = defaultdict(Counter)
    for k in key_rights:
        pair = (k["title_id"], k["territory"])
        r: dict[str, Any] = by_id.get(pair) or {}
        predicted = r.get("rights")
        confusion[(k["expected_rights"], str(predicted))] += 1
        ok = predicted == k["expected_rights"]
        refs_ok = True
        if ok and predicted == "cleared":
            refs_ok = set(k["clause_refs"]) <= set(r.get("clause_refs") or [])
            if not refs_ok:
                refs_missed += 1
                ok = False
        if predicted == "cleared" and k["expected_rights"] != "cleared":
            wrongly_cleared.add(pair)
        right += ok
        for tag in k["tags"] or ["untagged"]:
            per_tag[tag]["pairs"] += 1
            per_tag[tag]["right"] += ok
            per_tag[tag]["wrongly_cleared"] += pair in wrongly_cleared
        if not ok:
            wrong.append(
                {
                    "pair": pair,
                    "expected": k["expected_rights"],
                    "got": predicted,
                    "refs_missing": sorted(
                        set(k["clause_refs"]) - set(r.get("clause_refs") or [])
                    )
                    if r and predicted == "cleared"
                    else [],
                    "tags": k["tags"],
                }
            )
    return {
        "n": len(key_rights),
        "right": right,
        "refs_missed": refs_missed,
        "wrong": wrong,
        "confusion": confusion,
        "wrongly_cleared": wrongly_cleared,
        "per_tag": per_tag,
        "answered": sum(
            1 for k in key_rights if (k["title_id"], k["territory"]) in by_id
        ),
    }


def theme_titles(
    theme: dict[str, Any], key: dict[str, Any], titles: dict[str, dict[str, str]]
) -> set[str]:
    true_genre = {t["title_id"]: t["true_genre"] for t in key["titles"]}
    out = set()
    for k in key["rights"]:
        if k["territory"] != theme["territory"]:
            continue
        t = titles.get(k["title_id"])
        if (
            t
            and true_genre.get(k["title_id"]) in theme["genres"]
            and theme["year_from"] <= int(t["year"]) <= theme["year_to"]
        ):
            out.add(k["title_id"])
    return out


def pair_channels(
    themes: list[dict[str, Any]],
    channels: list[dict[str, Any]],
    key: dict[str, Any],
    titles: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    """Pair each theme with its matching channel by the statement's rule."""
    taken: set[str] = set()
    out = []
    for th in themes:
        members = theme_titles(th, key, titles)
        best: tuple[float, str] | None = None
        for ch in channels:
            ids = set(ch.get("title_ids") or [])
            if (
                ch["territory"] != th["territory"]
                or not ids
                or ch["channel_id"] in taken
            ):
                continue
            share = len(ids & members) / len(ids)
            if share >= 0.6 and (
                best is None or (-share, ch["channel_id"]) < (-best[0], best[1])
            ):
                best = (share, ch["channel_id"])
        channel = next(
            (c for c in channels if best and c["channel_id"] == best[1]), None
        )
        if channel:
            taken.add(channel["channel_id"])
        out.append(
            {
                "theme": th,
                "members": members,
                "channel": channel,
                "share": best[0] if best else 0.0,
                "decision": channel["decision"] if channel else "no_go",
            }
        )
    return out


def check_schedule(
    rows: list[dict[str, Any]],
    channel: dict[str, Any] | None,
    window: tuple[date, date],
    titles: dict[str, dict[str, str]],
    ad_minutes: float,
    cleared: set[tuple[str, str]],
) -> list[str]:
    """Every violation of the schedule rules for one channel's rows (empty = fine)."""
    problems: list[str] = []
    fmt = "%Y-%m-%dT%H:%M"
    start = datetime.combine(window[0], datetime.min.time())
    end = datetime.combine(window[1] + timedelta(days=1), datetime.min.time())
    rows = sorted(rows, key=lambda r: r["start_ts"])
    terr = channel["territory"] if channel else None
    try:
        slots = [
            (
                datetime.strptime(r["start_ts"], fmt),
                datetime.strptime(r["end_ts"], fmt),
                r["title_id"],
            )
            for r in rows
        ]
    except ValueError as exc:
        return [f"bad timestamp: {exc}"]
    if not slots:
        return ["no rows"]
    if slots[0][0] != start:
        problems.append(f"starts {slots[0][0]} not {start}")
    if slots[-1][1] != end:
        problems.append(f"ends {slots[-1][1]} not {end}")
    for (_s1, e1, _), (s2, _, _) in zip(slots, slots[1:], strict=False):
        if e1 != s2:
            problems.append(f"gap or overlap between {e1} and {s2}")
    last_start: dict[str, datetime] = {}
    episodes: dict[str, list[int]] = defaultdict(list)
    for i, (s, e, tid) in enumerate(slots):
        t = titles.get(tid)
        if t is None:
            problems.append(f"{tid} is not in the catalogue")
            continue
        if terr and (tid, terr) not in cleared:
            problems.append(f"{tid} is not cleared in {terr}")
        dur = int(t["duration_min"])
        want = dur + ad_minutes * math.ceil(dur / 60)
        if (e - s) != timedelta(minutes=want) and i != len(slots) - 1:
            problems.append(
                f"{tid} slot is {(e - s).total_seconds() / 60:.0f} min, expected {want:.0f}"
            )
        if (e - s) > timedelta(minutes=want):
            problems.append(f"{tid} slot is longer than {want:.0f} min")
        if tid in last_start and s - last_start[tid] < timedelta(hours=24):
            problems.append(
                f"{tid} restarts after {(s - last_start[tid]).total_seconds() / 3600:.1f} h"
            )
        last_start[tid] = s
        if t["series_id"]:
            episodes[t["series_id"]].append(int(t["episode_no"]))
    for sid, seq in episodes.items():
        order = sorted(set(seq))
        for a, b in zip(seq, seq[1:], strict=False):
            if order.index(b) != (order.index(a) + 1) % len(order):
                problems.append(f"series {sid} airs episode {b} after {a}")
                break
    return problems[:10]


# --- main --------------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data" / "out")
    parser.add_argument("--results-out", type=Path, default=RESULTS)
    parser.add_argument("--out", type=Path, default=SCORECARD)
    args = parser.parse_args()
    data_dir = args.data_dir.resolve()

    run = run_usecase(
        USECASE, data_dir=data_dir, unattended=True, results_out=args.results_out
    )
    shown = data_dir.relative_to(ROOT) if data_dir.is_relative_to(ROOT) else data_dir
    lines = [
        "# Scorecard",
        "",
        f"- Data: `{shown}`",
        f"- Generated: {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        f"- Run: {run.record.status}, {len(run.record.steps)} steps",
    ]
    if run.record.error:
        lines.append(f"- Error: {run.record.error}")
    if not args.results_out.exists():
        lines.append("- No results.json: the run failed or usecase.yaml has no results")
    elif not key_path(data_dir).exists():
        lines.append(
            "- No answer key in this data dir: results.json is written, nothing is scored"
        )
    else:
        lines += score(args.results_out, data_dir)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    if run.record.status == "failed":
        raise SystemExit(1)


def score(results_path: Path, data_dir: Path) -> list[str]:
    results = load_results(results_path)
    key_model = load_key(data_dir)  # only after the run, and only here
    key = key_model.records
    titles = {r["title_id"]: r for r in read_csv(find(data_dir, "titles.csv"))}
    costs = {r["key"]: float(r["value"]) for r in read_csv(find(data_dir, "costs.csv"))}
    meta = __import__("json").loads(
        (data_dir / "meta.json").read_text(encoding="utf-8")
    )
    as_of = date.fromisoformat(meta["as_of_date"])
    # live-only data (make build-out) has no planted opportunities or traps to score; rights and schedules are still scored
    live_only = (meta.get("live") or {}).get("signals") == "live-only"
    window = (as_of + timedelta(days=7), as_of + timedelta(days=13))
    got = {t: as_dicts(r) for t, r in results.records.items()}

    lines = [
        f"- Statement {key_model.statement}, seed {key_model.seed}; results statement {results.statement}",
        f"- Cost ${results.cost_usd:.4f}, {results.model_calls} model calls, {results.runtime_s:.1f}s",
    ]
    if not results.complete:
        lines.append("- PARTIAL results (a step failed): " + "; ".join(results.errors))

    # 1. rights
    rs = score_rights(key["rights"], got.get("rights", []))
    pct = rs["right"] / rs["n"]
    # 2. wrongly cleared among trap titles and tagged pairs
    themes = key["themes"]
    traps = [t for t in themes if t["expected_decision"] == "no_go"]
    trap_pairs = {
        (tid, t["territory"]) for t in traps for tid in theme_titles(t, key, titles)
    }
    tagged = {(k["title_id"], k["territory"]) for k in key["rights"] if k["tags"]}
    guarded = trap_pairs | tagged
    bad_guarded = sorted(rs["wrongly_cleared"] & guarded)
    # 3. opportunities
    pairing = pair_channels(themes, got.get("channels", []), key, titles)
    reals = [p for p in pairing if p["theme"]["expected_decision"] == "go"]
    traps_p = [p for p in pairing if p["theme"]["expected_decision"] == "no_go"]
    go_real = sum(p["decision"] == "go" for p in reals)
    go_trap = sum(p["decision"] == "go" for p in traps_p)
    # 4. schedules
    truth = {
        (k["title_id"], k["territory"])
        for k in key["rights"]
        if k["expected_rights"] == "cleared"
    }
    by_channel: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in got.get("schedule", []):
        by_channel[r["channel_id"]].append(r)
    channels_by_id = {c["channel_id"]: c for c in got.get("channels", [])}
    sched_problems = {
        cid: check_schedule(
            rows,
            channels_by_id.get(cid),
            window,
            titles,
            costs.get("ad_minutes_per_hour", 0.0),
            truth,
        )
        for cid, rows in sorted(by_channel.items())
    }
    bad_sched = {c: p for c, p in sched_problems.items() if p}
    # go channels must have a schedule
    go_without = [
        c["channel_id"]
        for c in got.get("channels", [])
        if c["decision"] == "go" and c["channel_id"] not in by_channel
    ]

    tests = [
        (
            "Rights-queue pairs right (three-way exact, clause refs included) >= 95%",
            pct >= 0.95,
            f"{pct:.1%} ({rs['right']}/{rs['n']})",
        ),
        (
            "No wrongly cleared pair among trap titles and tagged pairs",
            not bad_guarded,
            f"{len(bad_guarded)} of {len(guarded)} guarded pairs",
        ),
        (
            "At least 5 of 6 opportunities get a go",
            live_only or go_real >= 5,
            "not scored: live-only data has no planted opportunities"
            if live_only
            else f"{go_real} of {len(reals)}",
        ),
        (
            "None of the traps gets a go",
            live_only or go_trap == 0,
            "not scored: live-only data has no planted traps"
            if live_only
            else f"{go_trap} of {len(traps_p)}",
        ),
        (
            "Every schedule follows the schedule rules",
            not bad_sched and not go_without,
            f"{len(bad_sched)} of {len(by_channel)} schedules break rules; {len(go_without)} go channels without one",
        ),
    ]
    lines += ["", "## Pass test", "", "| Check | Result | Value |", "|---|---|---|"]
    lines += [
        f"| {name} | {'PASS' if ok else 'FAIL'} | {value} |"
        for name, ok, value in tests
    ]
    lines.append(
        f"\n**Overall: {'PASS' if all(ok for _, ok, _ in tests) else 'FAIL'}**"
    )

    lines += [
        "",
        "## Rights",
        "",
        f"- Answered {rs['answered']} of {rs['n']} pairs; right {rs['right']}; cleared with a missing clause ref {rs['refs_missed']}",
    ]
    lines.append(
        f"- Wrongly cleared (cleared when truth is not_cleared or unclear): {len(rs['wrongly_cleared'])} in all"
    )
    lines += [
        "",
        "| Truth \\ Predicted | cleared | not_cleared | unclear | missing |",
        "|---|---|---|---|---|",
    ]
    for truth_label in LABELS:
        cells = [str(rs["confusion"][(truth_label, p)]) for p in (*LABELS, "None")]
        lines.append(f"| {truth_label} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "### By case tag",
        "",
        "| Tag | Pairs | Right | Wrongly cleared |",
        "|---|---|---|---|",
    ]
    for tag, c in sorted(rs["per_tag"].items()):
        lines.append(
            f"| {tag} | {c['pairs']} | {c['right']} ({c['right'] / c['pairs']:.0%}) | {c['wrongly_cleared']} |"
        )

    lines += [
        "",
        "## Opportunities",
        "",
        "| Theme | Territory | Truth | Trap reason | Channel | Share | Decision |",
        "|---|---|---|---|---|---|---|",
    ]
    for p in pairing:
        th = p["theme"]
        ch = p["channel"]
        lines.append(
            f"| {th['trigger_topic']} | {th['territory']} | {th['expected_decision']} | {th['trap_reason'] or '-'} | "
            f"{ch['channel_id'] if ch else '-'} | {p['share']:.0%} | {p['decision']} |"
        )

    lines += ["", "## Schedules", ""]
    if bad_sched:
        lines += [f"- {cid}: " + "; ".join(p[:3]) for cid, p in bad_sched.items()]
    else:
        lines.append(f"- {len(by_channel)} schedules checked, no violations")
    if go_without:
        lines.append(f"- Go channels without a schedule: {', '.join(go_without)}")

    if "titles" in got and "titles" in key:
        # a key may list every title and flag the ones in the rights queue (in_queue)
        scored = [k for k in key["titles"] if k.get("in_queue", True)]
        joined = join(scored, got["titles"], ID_FIELDS["titles"])
        cat = sum(
            1 for k in scored if titles[k["title_id"]]["genre"] == k["true_genre"]
        ) / len(scored)
        lines += [
            "",
            "## True genre",
            "",
            f"- Accuracy {accuracy(joined, 'true_genre'):.1%} (the catalogue genre alone: {cat:.1%}); coverage {joined.coverage:.1%}",
        ]

    for rt in ("rights", "channels", "schedule", "titles"):
        recs = got.get(rt, [])
        if recs:
            lines.append(
                f"- {rt}: {len(recs)} records, {evidence_rate(recs):.0%} carry evidence"
            )

    if rs["wrong"]:
        lines += [
            "",
            f"## Rights cases to look at (first {MAX_LISTED} of {len(rs['wrong'])})",
            "",
            "| Title | Territory | Expected | Got | Missing refs | Tags |",
            "|---|---|---|---|---|---|",
        ]
        for w in rs["wrong"][:MAX_LISTED]:
            lines.append(
                f"| {w['pair'][0]} | {w['pair'][1]} | {w['expected']} | {w['got']} | {', '.join(w['refs_missing']) or '-'} | {', '.join(w['tags']) or '-'} |"
            )
    if bad_guarded:
        lines += ["", "## Wrongly cleared among trap titles and tagged pairs", ""] + [
            f"- {t} {c}" for t, c in bad_guarded[:MAX_LISTED]
        ]
    return lines


if __name__ == "__main__":
    main()
