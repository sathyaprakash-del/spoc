"""Backtest of the outlook trend models: pretend "today" was an earlier week, forecast the
next 4 and 13 weeks, and compare with what the data shows actually happened.

    make outlook-backtest DATA_DIR=data/out

Only trends_weekly.csv (plus topics.csv for each topic's genres) is read, and only weeks up
to each pretend "today" go into a forecast. Every model runs twice: without and with the
festival `calendar` from the outlook_trends step in usecase/usecase.yaml, so the calendar's
assumed lifts are tested against the data too. Writes research/outlook_backtest.md with:
  - mean absolute error of search interest, weeks 1-4 (next month) and 1-13 (next quarter)
  - "hot" calls: weeks forecast at uplift >= 1.5 against weeks that really were
"""

from __future__ import annotations

import argparse
import csv
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from blocks.forecast_trends.block import Method, forecast_series

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "outlook_backtest.md"
USECASE = ROOT / "usecase" / "usecase.yaml"
HOT = 1.5
# (label, method, phi)
MODELS: list[tuple[str, Method, float]] = [
    ("naive", "naive", 0.8),
    ("moving_avg", "moving_avg", 0.8),
    ("damped", "damped", 0.8),
    ("fade phi 0.8", "fade", 0.8),
    ("fade phi 0.9", "fade", 0.9),
    ("fade phi 0.95", "fade", 0.95),
    ("seasonal_naive", "seasonal_naive", 0.8),
    ("seasonal_fade", "seasonal_fade", 0.8),
]

Series = dict[tuple[str, str], list[tuple[date, float]]]


def load(data_dir: Path) -> tuple[Series, dict[str, set[str]]]:
    rows: Series = {}
    with (data_dir / "trends_weekly.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = (r["topic"], r["territory"])
            rows.setdefault(key, []).append(
                (date.fromisoformat(r["week"]), float(r["search_interest"]))
            )
    genres: dict[str, set[str]] = {}
    with (data_dir / "topics.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            genres.setdefault(r["topic"], set()).add(r["genre"])
    return {k: sorted(v) for k, v in rows.items()}, genres


def load_calendar(path: Path) -> list[dict[str, Any]]:
    spec = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for step in spec.get("steps", []):
        if step.get("block") == "forecast_trends":
            return list((step.get("settings") or {}).get("calendar") or [])
    return []


def calendar_lift(
    calendar: list[dict[str, Any]], genres: set[str], territory: str, week: date
) -> float:
    days = {(week + timedelta(days=i)).strftime("%m-%d") for i in range(7)}
    lift = 1.0
    for c in calendar:
        if str(c["month_day"]) not in days:
            continue
        if c.get("territories") and territory not in c["territories"]:
            continue
        if c.get("genres") and not genres & set(c["genres"]):
            continue
        lift *= float(c.get("lift", 1.0))
    return lift


def backtest(
    series: Series,
    genres: dict[str, set[str]],
    origins: list[int],
    calendar: list[dict[str, Any]],
) -> dict[str, dict[str, float]]:
    stats: dict[str, dict[str, float]] = {}
    for use_cal in (False, True):
        for label, method, phi in MODELS:
            err4 = err13 = n4 = n13 = 0.0
            tp = fp = fn = touched = 0
            for (topic, terr), pts in series.items():
                values = [v for _, v in pts]
                weeks = [w for w, _ in pts]
                for t in origins:
                    if t + 13 >= len(values) or t < 12:
                        continue
                    history = values[: t + 1]
                    mean = sum(history[-12:]) / 12
                    pred = forecast_series(history, 13, method, phi=phi)
                    for h in range(1, 14):
                        p, a = pred[h - 1], values[t + h]
                        if use_cal:
                            lift = calendar_lift(
                                calendar, genres.get(topic, set()), terr, weeks[t + h]
                            )
                            touched += lift != 1.0
                            p = min(100.0, p * lift)
                        err13 += abs(p - a)
                        n13 += 1
                        if h <= 4:
                            err4 += abs(p - a)
                            n4 += 1
                        if mean > 0:
                            ph, ah = p / mean >= HOT, a / mean >= HOT
                            tp += ph and ah
                            fp += ph and not ah
                            fn += ah and not ph
            name = f"{label} + calendar" if use_cal else label
            stats[name] = {
                "mae_month": err4 / n4 if n4 else 0.0,
                "mae_quarter": err13 / n13 if n13 else 0.0,
                "hot_true": tp,
                "hot_false": fp,
                "hot_missed": fn,
                "calendar_weeks": touched,
            }
    return stats


def report(
    data_dir: Path,
    origins: list[int],
    stats: dict[str, dict[str, float]],
    pairs: int,
    calendar: list[dict[str, Any]],
) -> str:
    best = min(stats, key=lambda m: stats[m]["mae_quarter"])
    plain = {k: v for k, v in stats.items() if not k.endswith("+ calendar")}
    best_plain = min(plain, key=lambda m: plain[m]["mae_quarter"])
    fade = stats["fade phi 0.8"]
    fade_cal = stats["fade phi 0.8 + calendar"]
    lines = [
        "# Outlook backtest",
        "",
        f"Data: `{data_dir}`, {pairs} topic/territory series. Pretend-today weeks (index from "
        f"the first week): {', '.join(map(str, origins))}. Each forecast sees only weeks up to "
        "its pretend today and is compared with the next 13 weeks of the data. Calendar: "
        f"{len(calendar)} days from the outlook_trends step in usecase.yaml "
        f"({', '.join(str(c['name']) for c in calendar) or 'none'}).",
        "",
        "| Model | Error, next month (weeks 1-4) | Error, next quarter (weeks 1-13) | Hot weeks found | False hot | Hot missed | Forecast weeks lifted by calendar |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, s in stats.items():
        lines.append(
            f"| {name} | {s['mae_month']:.2f} | {s['mae_quarter']:.2f} | {int(s['hot_true'])} | "
            f"{int(s['hot_false'])} | {int(s['hot_missed'])} | {int(s['calendar_weeks'])} |"
        )
    lines += [
        "",
        "Error is the mean absolute difference in search interest (0-100 scale). A hot week "
        f"is uplift >= {HOT} against the 12-week mean at pretend today.",
        "",
        f"Lowest quarter error overall: **{best}**; without the calendar: **{best_plain}**.",
        f"Calendar effect on fade (phi 0.8): quarter error {fade['mae_quarter']:.2f} without, "
        f"{fade_cal['mae_quarter']:.2f} with; false hot weeks {int(fade['hot_false'])} without, "
        f"{int(fade_cal['hot_false'])} with.",
        "",
        "Limits: the history is noise around a flat level per series plus the yearly festival "
        "bumps the generator plants (SEASONS in data/generate.py) before the latest 12 weeks. "
        "Planted spikes sit only in the last weeks before as_of_date, so no backtest window "
        "contains one. Seasonal models need at least two past years; on 52-week data they "
        "fall back to no season. The seasons are ones we planted, so a seasonal model "
        "finding them shows the pipeline works, not how real audiences behave.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data" / "out")
    parser.add_argument(
        "--origins",
        type=int,
        nargs="+",
        default=None,
        help="pretend-today week indexes (default: six spread over the last year)",
    )
    parser.add_argument("--usecase", type=Path, default=USECASE)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    series, genres = load(args.data_dir)
    calendar = load_calendar(args.usecase)
    if args.origins is None:
        n = len(next(iter(series.values())))
        args.origins = [n - 14 - 8 * i for i in range(6)][::-1]
    stats = backtest(series, genres, args.origins, calendar)
    text = report(args.data_dir, args.origins, stats, len(series), calendar)
    args.out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
