"""The CSV job: Tamil and Telugu trends for the last N days, written as four CSV tables.

    make trends                      # last 10 complete days, written to data/out/live/
    uv run python -m scout.trends --languages ta te --days 10 --out data/out/live

All the logic is in scout/logic.py. This file only connects it to the world: the safe web layer, the
MCP servers (Trendzeist, Apify), the model, and the CSV files.
"""

from __future__ import annotations

import argparse
import csv
import os
from dataclasses import replace
from pathlib import Path
from typing import Any

from contract.model import make_model
from scout.logic import COLUMNS, PROJECTS, collect
from scout.mcp import McpClient, McpConfig
from scout.spend import ApifyGuard
from scout.tools import make_callables
from scout.web import Policy, SafeWeb, make_backend


def merge_snapshots(path: Path, new: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Google's trending lists show only the present, so every run adds its own dated snapshot."""
    old: dict[str, dict[str, Any]] = {}
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as f:
            old = {r["snapshot_id"]: dict(r) for r in csv.DictReader(f)}
    for r in new:
        old[str(r["snapshot_id"])] = r
    return sorted(
        old.values(),
        key=lambda r: (str(r["snapshot_date"]), str(r["list_region"]), int(r["rank"])),
    )


def write_csv(out: Path, tables: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    out.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for name, rows in tables.items():
        path = out / f"{name}.csv"
        if name == "trend_snapshots":
            rows = merge_snapshots(path, rows)  # history: earlier runs' snapshots stay
        with path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS[name], lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        counts[name] = len(rows)
    return counts


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument(
        "--languages", nargs="+", default=["ta", "te"], choices=sorted(PROJECTS)
    )
    ap.add_argument("--days", type=int, default=10)
    ap.add_argument("--out", type=Path, default=Path("data/out/live"))
    ap.add_argument("--cache", type=Path, default=Path("runs/scout/raw"))
    ap.add_argument(
        "--no-model",
        action="store_true",
        help="skip the model: categories stay 'unknown'",
    )
    ap.add_argument(
        "--no-trendzeist",
        action="store_true",
        help="skip Google Trends state data and Google News counts",
    )
    ap.add_argument(
        "--apify-calls",
        type=int,
        default=5,
        help="paid Apify web searches allowed in this run (0 = none)",
    )
    ap.add_argument(
        "--apify-usd",
        type=float,
        default=0.50,
        help="stop paid calls after this spend in this run",
    )
    ap.add_argument(
        "--enrich-top",
        type=int,
        default=15,
        help="topics per language that get Trendzeist and Apify evidence",
    )
    ap.add_argument(
        "--max-wait",
        type=float,
        default=180.0,
        help="seconds to wait out Google Trends cooldowns in this run",
    )
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--max-fetches", type=int, default=800)
    ap.add_argument("--web-backend", default="mcp", choices=["mcp", "urllib"])
    args = ap.parse_args()

    # This job makes a few hundred cached API calls and the top lists are large: raise the
    # agent-sized caps (the agent's own limits in config/scout_sources.yaml stay as they are).
    policy = replace(Policy.load(trend_job=True), max_fetches=args.max_fetches)
    web = SafeWeb(
        make_backend(args.web_backend), policy, args.cache, refresh=args.refresh
    )
    use_mcp = not args.no_trendzeist or args.apify_calls > 0
    mcp = (
        McpClient(McpConfig.load(), args.cache, refresh=args.refresh)
        if use_mcp
        else None
    )
    guard: ApifyGuard | None = None
    if mcp is not None and args.apify_calls > 0 and os.environ.get("APIFY_TOKEN"):
        guard = ApifyGuard(
            os.environ["APIFY_TOKEN"],
            max_usd=args.apify_usd,
            max_calls=args.apify_calls,
        )
        guard.start()
    try:
        calls = make_callables(
            web, None if args.no_trendzeist else mcp, mcp if guard else None, guard
        )
        model = None if args.no_model else make_model()
        tables = collect(
            get=calls.get, feeds=web.policy.feeds, languages=args.languages, days=args.days, model=model,
            trendzeist=calls.trendzeist, trendzeist_cached=calls.trendzeist_cached, search=calls.search, enrich_top=args.enrich_top, max_wait_s=args.max_wait,
        )  # fmt: skip
        if guard is not None:
            print(
                f"apify: {guard.calls} paid calls, ${guard.spent_usd:.4f} spent this run"
            )
    finally:
        web.close()
        if mcp is not None:
            mcp.close()
    counts = write_csv(args.out, tables)
    for name, n in counts.items():
        print(f"  {name:20} {n:>5} rows -> {args.out / (name + '.csv')}")


if __name__ == "__main__":
    main()
