"""Readable report of the weekly channel outlook: which weeks each trending theme can run in,
the week picked for next month and next quarter, and the titles to run.

    make outlook-report DATA_DIR=data/out

Runs usecase/usecase.yaml unattended as a dry run (nothing goes to the outbox) and writes
research/outlook_report.md from the `outlook` step's output.
"""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path
from typing import Any

from usecase.run import ROOT, run_usecase

OUT = ROOT / "research" / "outlook_report.md"
ICON = {"available": "yes", "not_trending": "-", "blocked": "no"}


def money(x: float) -> str:
    return f"{x:,.0f}"


def plain_reason(r: dict[str, Any]) -> str:
    """Why this week was picked, in everyday words."""
    parts: list[str] = []
    for d in r["drivers"]:
        if d.startswith("learned season x"):
            pct = round((float(d.split("x")[1]) - 1) * 100)
            parts.append(
                f"in past years, searches for this theme rose about {pct}% in this week"
            )
        elif d.startswith("confirmed by "):
            name, _, why = d[len("confirmed by ") :].partition(": ")
            note = "" if why.endswith("(calendar setting)") else f" ({why.rstrip('.')})"
            parts.append(f"this is the week of {name}{note}")
        elif d.startswith("moment "):
            name = d[len("moment ") :].split(" x")[0]
            why = d.partition(": ")[2]
            guess = (
                " (named by AI, not seen in past data, so only a small boost)"
                if "(AI only)" in d
                else ""
            )
            parts.append(f"{name} falls this week{guess}: {why.rstrip('.')}")
        elif d.startswith("busy elsewhere: "):
            name = d[len("busy elsewhere: ") :].split(": ")[0]
            parts.append(f"{name} may pull some viewers away")
        elif d.startswith("event "):
            parts.append(f"a related event is coming ({d.split(' on ')[-1]})")
        elif d.startswith("calendar "):
            parts.append(f"it is a festival week ({d[9:].split(' (')[0]})")
    if not parts:
        parts.append("searches are expected to stay high")
    pct_now = round((r["predicted_uplift"] - 1) * 100)
    return (
        f"{(lambda t: t[:1].upper() + t[1:])('; '.join(parts))}, so it should be about {pct_now}% more popular than "
        f"normal. {len(r['titles'])} matching titles are allowed by contract that week, enough "
        f"to fill {r['slot_hours']:.0f} hours (24 needed), and ads should earn "
        f"{r['revenue']:,.0f} against {r['cost']:,.0f} of costs."
    )


def recommended_table(
    recs: list[dict[str, Any]], month: str, quarter: str
) -> list[str]:
    picks = sorted(
        (r for r in recs if r["decision"] == "recommend"),
        key=lambda r: (r["week_start"], r["topic"], r["territory"]),
    )
    if not picks:
        return [f"No channel is recommended in {month} or {quarter}."]
    rows = [
        "| Window | Week | Dates | Theme | Territory | Reason | Uplift | Titles | Revenue | Cost | Profit |",
        "|---|---:|---|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in picks:
        why = plain_reason(r)
        rows.append(
            f"| {month if r['horizon'] == 'month' else quarter} | {r['week']} | "
            f"{r['week_start']} to {r['week_end']} | {r['topic']} | {r['territory']} | {why} | "
            f"{r['predicted_uplift']:.2f} | {len(r['titles'])} | {r['revenue']:,.0f} | "
            f"{r['cost']:,.0f} | {r['profit']:,.0f} |"
        )
    return rows


def render(out: dict[str, Any], plan: dict[str, Any], as_of: str) -> str:
    recs = out["recommendations"]
    status = out["week_status"]
    themes = sorted({(r["topic"], r["territory"]) for r in recs})
    weeks = [w for w in plan["weeks"] if w["in_month"] or w["in_quarter"]]
    month, quarter = plan["month_label"], plan["quarter_label"]
    lines = [
        "# Weekly channel outlook",
        "",
        f"As of {as_of}. The launch week (from {plan['launch_start']}) is decided by the judged "
        f"chain. Each outlook channel runs one week. Next month = **{month}**, next quarter = "
        f"**{quarter}**; a week belongs to the one it starts in.",
        "",
        "| Week | Dates | Window |",
        "|---:|---|---|",
        *[
            f"| {w['week']} | {w['start']} to {w['end']} | {month if w['in_month'] else quarter} |"
            for w in weeks
        ],
        "",
        "## Recommended channels",
        "",
        *recommended_table(recs, month, quarter),
        "",
        "## Summary",
        "",
        f"| Theme | Territory | Next month ({month}) | Next quarter ({quarter}) |",
        "|---|---|---|---|",
    ]
    for topic, terr in themes:
        cells = []
        for horizon in ("month", "quarter"):
            r = next(
                (
                    x
                    for x in recs
                    if (x["topic"], x["territory"], x["horizon"])
                    == (topic, terr, horizon)
                ),
                None,
            )
            if r is None:
                cells.append("-")
            elif r["decision"] == "recommend":
                n = next(
                    s["cleared_titles"]
                    for s in status
                    if (s["topic"], s["territory"], s["week"])
                    == (topic, terr, r["week"])
                )
                cells.append(
                    f"**week {r['week']}** ({r['week_start']} to {r['week_end']}), "
                    f"{n} cleared titles, profit {money(r['profit'])}"
                )
            else:
                cells.append(f"skip: {r['reason']}")
        lines.append(f"| {topic} | {terr} | {cells[0]} | {cells[1]} |")

    lines += [
        "",
        "## Which weeks each theme can run",
        "",
        "yes = trending, enough cleared titles (24 h) and profitable; no = trending but blocked; "
        "- = not forecast to trend (uplift below 1.5).",
        "",
        "| Theme | Territory | " + " | ".join(f"W{w['week']}" for w in weeks) + " |",
        "|---|---|" + "---|" * len(weeks),
    ]
    for topic, terr in themes:
        row = {
            s["week"]: s
            for s in status
            if (s["topic"], s["territory"]) == (topic, terr)
        }
        lines.append(
            f"| {topic} | {terr} | "
            + " | ".join(
                ICON[row[w["week"]]["status"]] if w["week"] in row else ""
                for w in weeks
            )
            + " |"
        )

    for topic, terr in themes:
        lines += ["", f"## {topic} - {terr}", ""]
        lines += [
            "| Week | Dates | Forecast uplift | Cleared titles | Slot hours | Revenue | Cost | Status |",
            "|---:|---|---:|---:|---:|---:|---:|---|",
        ]
        for s in status:
            if (s["topic"], s["territory"]) != (topic, terr):
                continue
            lines.append(
                f"| {s['week']} | {s['week_start']} to {s['week_end']} | {s['predicted_uplift']:.2f} | "
                f"{s['cleared_titles']} | {s['slot_hours']:.1f} | {money(s['revenue'])} | "
                f"{money(s['cost'])} | {s['status']}: {s['reason']} |"
            )
        for horizon, label in (
            ("month", f"Next month ({month})"),
            ("quarter", f"Next quarter ({quarter})"),
        ):
            r = next(
                (
                    x
                    for x in recs
                    if (x["topic"], x["territory"], x["horizon"])
                    == (topic, terr, horizon)
                ),
                None,
            )
            if r is None:
                continue
            lines += ["", f"**{label}:** {r['decision']} - {r['reason']}"]
            if r["decision"] != "recommend":
                continue
            lines += [
                "",
                f"Revenue {money(r['revenue'])}, cost {money(r['cost'])}, profit "
                f"{money(r['profit'])}, {r['slot_hours']:.1f} h of slots. Titles (best first, "
                f"up to the listing limit):",
                "",
                "| Title | Year | Genre | Minutes | Storage | Expected weekly hours | Revenue | Prep cost | Contract clauses |",
                "|---|---:|---|---:|---|---:|---:|---:|---|",
            ]
            for t in r["titles"]:
                lines.append(
                    f"| {t['title_id']} | {t['year']} | {t['genre']} | {t['duration_min']} | "
                    f"{t['storage_tier']} | {t['expected_weekly_hours']:,.0f} | {money(t['revenue'])} | "
                    f"{money(t['prep_cost'])} | {', '.join(t['clause_refs'])} |"
                )
    if not themes:
        lines += [
            "",
            f"No theme is forecast to trend (uplift >= 1.5) in any week of {month} or {quarter}, "
            "so there is nothing to recommend. Today's spikes fade before then with the current "
            "forecast settings; a calendar day or upcoming event with a big enough lift, or a "
            "slower fade (higher phi), would bring themes in.",
        ]
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data" / "out")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = run_usecase(
            ROOT / "usecase" / "usecase.yaml",
            data_dir=args.data_dir,
            unattended=True,
            results_out=Path(tmp) / "results.json",
            write_record=False,
            model=None,
            log=lambda _line: None,
        )
    out = result.outputs["outlook"].model_dump(mode="json")
    plan = result.outputs["outlook_weeks"].model_dump(mode="json")
    as_of = str(result.outputs["kpis"].model_dump(mode="json")["as_of_date"])
    text = render(out, plan, as_of)
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
