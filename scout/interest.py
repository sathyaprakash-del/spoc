"""Google search interest for the topics that can become channel themes.

    uv run python -m scout.interest --out data/out/live        # make trends runs it after collecting

Google Trends gives each query a 0-100 curve scaled to its own peak, so two topics asked about separately cannot be
compared. Topics are therefore asked about five at a time, and every batch carries one common anchor topic: the anchor's
level in each batch gives the factor that puts all the batches on one scale. A topic in a batch whose anchor showed
nothing cannot be put on that scale and is marked `comparable = no`.

The output is live/trend_interest.csv, one row per topic:
    interest_week     the mean of the last 7 days (the number to rank by; on the shared scale below)
    interest_latest   the latest value (0-100, on the shared scale; the highest peak of all is 100)
    interest_mean     the mean over the timeframe
    interest_peak     the highest value in the timeframe, and interest_peak_date its day
    direction         what Google says about the movement: new, rising, steady, falling
Everything comes from Google Trends through the Trendzeist MCP server; a topic Google could not answer for has no row.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from contract.model import make_model
from scout.english import english_names
from scout.logic import Patience, ToolError, trendzeist_call
from scout.mcp import McpClient, McpConfig, McpError

COLUMNS = [
    "topic_id", "query", "geo", "timeframe", "batch", "interest_week", "interest_latest", "interest_mean", "interest_peak",
    "interest_peak_date", "direction", "comparable", "source", "fetched_at",
]  # fmt: skip
BATCH = 5  # Google Trends compares at most five keywords in one query
SOURCE = "Google Trends via Trendzeist (unofficial reader)"

Call = Callable[[str, dict[str, Any]], str | None]


@dataclass
class Item:
    topic_id: str
    query: str  # the name to ask Google about, in English
    score: float  # the trend score: the first batch holds the best-scoring topics


def parse_summary(text: str) -> dict[str, dict[str, Any]]:
    """keyword -> {mean, latest, week, peak, peak_date, direction}, for the keywords Google had data for.
    `week` is the mean of the points in the last 7 days of the curve."""
    data = json.loads(text)
    points = data.get("points") or []
    last = datetime.fromisoformat(points[-1]["date"]) if points else None
    out: dict[str, dict[str, Any]] = {}
    for k, v in (data.get("summary") or {}).items():
        if isinstance(v, dict) and v.get("available"):
            recent = [
                float(p["values"].get(k) or 0)
                for p in points
                if last is not None
                and (last - datetime.fromisoformat(p["date"])).days < 7
            ]
            out[k] = {
                **v,
                "week": sum(recent) / len(recent)
                if recent
                else float(v.get("latest") or 0),
                "weeks": _weeks(points, k),
            }
    return out


def _weeks(points: list[dict[str, Any]], keyword: str) -> dict[str, float]:
    """Monday of the week -> the mean of the days of that week in the curve (a week with fewer than 4 days is left out)."""
    days: dict[str, list[float]] = {}
    for p in points:
        d = datetime.fromisoformat(p["date"]).date()
        monday = (d - timedelta(days=d.weekday())).isoformat()
        days.setdefault(monday, []).append(float(p["values"].get(keyword) or 0))
    return {m: sum(v) / len(v) for m, v in sorted(days.items()) if len(v) >= 4}


def collect(
    call: Call,
    items: list[Item],
    timeframe: str = "today 3-m",
    geo: str = "IN",
    log: Callable[[str], None] = print,
    weekly: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """One row per topic Google answered for, all on one scale. When `weekly` is a list, it gets one row per topic and
    week (topic_id, week, interest) on the same scale: the weekly curve the build uses for trends_weekly."""
    items = sorted(items, key=lambda i: -i.score)
    if not items:
        return []
    unique: list[Item] = []
    names: set[str] = set()
    for i in items:  # one row per query
        if i.query.lower() not in names:
            names.add(i.query.lower())
            unique.append(i)
    anchor = unique[0]
    raw: dict[
        str, dict[str, Any]
    ] = {}  # topic_id -> {latest, mean, peak, peak_date, direction, batch, factor}
    ref_mean: float | None = None
    batch_no = 0
    rest = [i for i in unique if i.topic_id != anchor.topic_id]
    for start in range(0, max(len(rest), 1), BATCH - 1):
        group = [anchor, *rest[start : start + BATCH - 1]]
        text = call(
            "interest_over_time",
            {"keywords": [g.query for g in group], "timeframe": timeframe, "geo": geo},
        )
        batch_no += 1
        if text is None:
            log(
                f"  interest: batch {batch_no} not answered; its topics have no interest this run"
            )
            continue
        got = parse_summary(text)
        anchor_mean = float(got.get(anchor.query, {}).get("mean", 0) or 0)
        if ref_mean is None:
            if anchor_mean <= 0 and got:
                # the anchor showed nothing: the topic with the most interest in this batch becomes the anchor
                best = max(
                    group, key=lambda g: float(got.get(g.query, {}).get("mean", 0) or 0)
                )
                if float(got.get(best.query, {}).get("mean", 0) or 0) > 0:
                    anchor, anchor_mean = best, float(got[best.query]["mean"])
            if anchor_mean > 0:
                ref_mean = anchor_mean
        factor: float | None = (
            1.0
            if batch_no == 1 and ref_mean
            else (ref_mean / anchor_mean if ref_mean and anchor_mean > 0 else None)
        )
        for g in group:
            s = got.get(g.query)
            if s is None or (g.topic_id in raw and g.topic_id == anchor.topic_id):
                continue
            raw[g.topic_id] = {
                **s,
                "batch": batch_no,
                "factor": factor,
                "query": g.query,
            }
    peaks = [float(r["peak"]) * r["factor"] for r in raw.values() if r["factor"]]
    top = max(peaks, default=0.0)
    norm = 100.0 / top if top > 0 else 1.0
    fetched = datetime.now().isoformat(timespec="seconds")
    rows = []
    for tid, r in raw.items():
        comparable = r["factor"] is not None
        k = (r["factor"] or 1.0) * (norm if comparable else 1.0)
        if weekly is not None and comparable:
            weekly.extend(
                {"topic_id": tid, "week": w, "interest": round(v * k, 2)}
                for w, v in r.get("weeks", {}).items()
            )
        rows.append(
            {
                "topic_id": tid, "query": r["query"], "geo": geo, "timeframe": timeframe, "batch": r["batch"],
                "interest_week": round(float(r["week"]) * k, 1), "interest_latest": round(float(r["latest"]) * k, 1), "interest_mean": round(float(r["mean"]) * k, 1),
                "interest_peak": round(float(r["peak"]) * k, 1), "interest_peak_date": r.get("peak_date") or "",
                "direction": r.get("direction") or "", "comparable": "yes" if comparable else "no", "source": SOURCE,
                "fetched_at": fetched,
            }
        )  # fmt: skip
    return rows


WEEKLY_COLUMNS = ["topic_id", "week", "interest"]


def write_weekly(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=WEEKLY_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def write(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write the rows; what an earlier run read for other regions stays (a region's rows are replaced by its own run)."""
    regions = {r["geo"] for r in rows}
    kept = [r for r in _read(path) if r["geo"] not in regions] if regions else []
    rows = [*kept, *rows]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def pick_items(live: Path, top: int, model: Any, film_only: bool = True) -> list[Item]:
    """The topics worth asking Google about: best trend score first, named in English. Film-relevant ones only, unless
    `film_only` is off (the themes read every trend of a region, not only films)."""
    topics = {t["topic_id"]: t for t in _read(live / "trend_topics.csv")}
    best: dict[str, float] = {}
    for e in _read(live / "trend_events.csv"):
        best[e["topic_id"]] = max(
            best.get(e["topic_id"], 0.0), float(e["trend_score"] or 0)
        )
    ranked = sorted(
        (
            t
            for tid, t in topics.items()
            if tid in best
            and (not film_only or t["film_relevance"] in ("high", "medium"))
        ),
        key=lambda t: -best[t["topic_id"]],
    )[:top]
    english = english_names(
        [t["canonical_name"] for t in ranked], live / "english_names.json", model
    )
    return [
        Item(
            t["topic_id"],
            " ".join(
                english.get(t["canonical_name"], t["canonical_name"])
                .replace(",", " ")
                .split()
            ),
            best[t["topic_id"]],
        )
        for t in ranked
    ]


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--out", type=Path, default=Path("data/out/live"))
    ap.add_argument("--cache", type=Path, default=Path("runs/scout/raw"))
    ap.add_argument(
        "--top", type=int, default=25, help="topics asked about, best trend score first"
    )
    ap.add_argument(
        "--timeframe",
        default="today 3-m",
        choices=["today 1-m", "today 3-m", "today 12-m"],
    )
    ap.add_argument(
        "--max-wait",
        type=float,
        default=180.0,
        help="seconds to wait out Google Trends cooldowns",
    )
    ap.add_argument(
        "--geo",
        default="IN",
        help="the region whose interest is read: IN, or a state such as IN-TN",
    )
    ap.add_argument(
        "--no-weekly",
        action="store_true",
        help="keep the weekly curves of the first region: do not replace them",
    )
    ap.add_argument("--no-model", action="store_true")
    args = ap.parse_args()
    items = pick_items(args.out, args.top, None if args.no_model else make_model())
    mcp = McpClient(McpConfig.load(), args.cache)
    patience = Patience(budget_s=args.max_wait)

    def tz(tool: str, a: dict[str, Any]) -> str:
        try:
            return mcp.call("trendzeist", tool, a)
        except McpError as exc:
            raise ToolError(str(exc)) from exc

    weekly: list[dict[str, Any]] = []
    try:
        rows = collect(
            lambda tool, a: trendzeist_call(
                lambda t, x: tz(t, x), patience, tool, a, print
            ),
            items,
            args.timeframe,
            geo=args.geo,
            log=print,
            weekly=weekly,
        )
    finally:
        mcp.close()
    if rows or not (args.out / "trend_interest.csv").is_file():
        write(
            args.out / "trend_interest.csv", rows
        )  # a run Google refused keeps the last good file
        if not args.no_weekly:
            write_weekly(args.out / "trend_interest_weekly.csv", weekly)
    print(
        f"  interest: {len(rows)} of {len(items)} topics answered -> {args.out / 'trend_interest.csv'}"
    )
    if items and not rows:
        raise SystemExit(f"Google Trends answered for none of the {len(items)} topics")


if __name__ == "__main__":
    main()
