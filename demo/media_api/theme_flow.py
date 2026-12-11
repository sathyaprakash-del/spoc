"""One trend theme taken through the launch steps, from the dataset's CSV files and the run's saved records.

Same fixed formulas as blocks/forecast_economics and the 24-hour rule of blocks/schedule_channel:
  slot = duration + ad_minutes_per_hour x hours (rounded up); the cleared titles loop for 7 days and must fill 24 hours
  weekly hours = mean monthly hours of the genre in the territory / 4.3 x uplift
  revenue = weekly hours x impressions_per_viewing_hour x fill rate x CPM / 1000
  cost = prep per hour (storage tier) x hours, once, + 7 x stream cost per channel day
shortcut: uses the catalogue genre, not the inferred one; uplift is the best of the theme's names found in trends_weekly (1.0 if none)
"""

from __future__ import annotations

import csv
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from contract.layout import find

MAX_FIT = 15  # titles kept for a theme, unless more are needed to fill 24 hours


def _rows(folder: Path, name: str) -> list[dict[str, str]]:
    path = find(folder, name)
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def build_flow(
    folder: Path, meta: dict[str, Any], records: dict[str, Any], rank: int
) -> dict[str, Any] | None:
    themes = [t for t in _rows(folder, "trend_themes.csv") if t["rank"] == str(rank)]
    matches = [
        m for m in records.get("theme_matches", []) if m.get("theme_rank") == rank
    ]
    if not themes or not matches:
        return None
    theme = themes[0]
    as_of = date.fromisoformat(meta["as_of_date"])
    start = as_of + timedelta(
        days=int(meta.get("params", {}).get("launch_offset_days", 7))
    )
    costs = {r["key"]: float(r["value"]) for r in _rows(folder, "costs.csv")}
    titles = {r["title_id"]: r for r in _rows(folder, "titles.csv")}
    rights = {(r["title_id"], r["territory"]): r for r in records.get("rights", [])}

    # The best MAX_FIT titles that fit, by score and then by their serial number in the match list. If their cleared
    # hours fall short of 24, the next titles are added until the week can be filled.
    ranked = sorted(
        (m for m in matches if m.get("agent_check") != "does not fit"),
        key=lambda m: (
            -m.get("score", 0)
        ),  # sorted() is stable: ties keep the match list's serial order
    )

    def cleared_minutes(m: dict[str, Any]) -> float:
        terr = m.get("territory", "IN")
        return sum(
            float(titles[t]["duration_min"])
            + ad_per_hour * math.ceil(float(titles[t]["duration_min"]) / 60)
            for t in m.get("title_ids", [])
            if t in titles and rights.get((t, terr), {}).get("rights") == "cleared"
        )

    ad_per_hour = costs.get("ad_minutes_per_hour", 6)
    fits: list[dict[str, Any]] = []
    loop_minutes = 0.0
    for m in ranked:
        if len(fits) >= MAX_FIT and loop_minutes >= 1440:
            break
        fits.append(m)
        loop_minutes += cleared_minutes(m)
    kept = {m["key"] for m in fits}
    archive = [
        {
            k: m.get(k)
            for k in (
                "kind",
                "key",
                "title",
                "year",
                "genre",
                "cast",
                "episodes",
                "why",
                "agent_check",
                "agent_note",
            )
        }
        | {"fit": m["key"] in kept}
        | (
            {"agent_note": f"only the best {MAX_FIT} titles are kept"}
            if m.get("agent_check") != "does not fit" and m["key"] not in kept
            else {}
        )
        for m in matches
    ]

    # Rights, per title that fits (a show is its episodes)
    rights_rows, cleared = [], []
    for m in fits:
        terr = m.get("territory", "IN")
        for tid in m.get("title_ids", []):
            r = rights.get((tid, terr), {})
            status = r.get("rights", "unclear")
            rights_rows.append(
                {
                    "title_id": tid,
                    "title": m["title"],
                    "territory": terr,
                    "decision": status,
                    "refs": r.get("clause_refs", []),
                    "reason": r.get("reason", ""),
                }
            )
            if status == "cleared" and tid in titles:
                cleared.append((tid, terr, m["title"]))

    # Schedule: the cleared titles in a loop, ad time included in each slot
    ad_min = costs.get("ad_minutes_per_hour", 6)
    slots = []
    for tid, terr, name in cleared:
        dur = float(titles[tid]["duration_min"])
        slots.append(
            {
                "title_id": tid,
                "title": name,
                "dur": dur,
                "ads": ad_min * math.ceil(dur / 60),
                "tier": titles[tid]["storage_tier"],
                "genre": titles[tid]["genre"],
                "territory": terr,
            }
        )
    loop = sum(s["dur"] + s["ads"] for s in slots)
    enough = loop >= 1440
    days: dict[str, list[dict[str, Any]]] = {}
    if enough:
        t, i, end = 0.0, 0, 7 * 1440.0
        origin = datetime.combine(start, datetime.min.time())
        while t < end:
            sl = slots[i % len(slots)]
            e = min(t + sl["dur"] + sl["ads"], end)
            row = titles[sl["title_id"]]
            info = {
                "title_id": sl["title_id"],
                "start_ts": (origin + timedelta(minutes=t)).isoformat(
                    timespec="minutes"
                ),
                "end_ts": (origin + timedelta(minutes=e)).isoformat(timespec="minutes"),
                "kind": row.get("kind", ""),
                "genre": row.get("genre", ""),
                "year": row.get("year", ""),
                "series_id": row.get("series_id", ""),
                "episode_no": row.get("episode_no", ""),
            }
            d = int(t // 1440)
            while t < e:  # a slot that crosses midnight is drawn as two pieces
                cut = min(e, (d + 1) * 1440)
                days.setdefault((start + timedelta(days=d)).isoformat(), []).append(
                    {
                        **info,
                        "from_h": round((t - d * 1440) / 60, 4),
                        "to_h": round((cut - d * 1440) / 60, 4),
                    }
                )
                t, d = cut, d + 1
            t, i = e, i + 1

    # Money
    names = [n.strip() for n in theme.get("names", "").split(";") if n.strip()]
    weekly: dict[str, list[tuple[str, float]]] = {}
    for r in _rows(folder, "trends_weekly.csv"):
        if r["topic"] in names and r["week"] <= as_of.isoformat():
            weekly.setdefault(r["topic"], []).append(
                (r["week"], float(r["search_interest"]))
            )
    uplifts = {}
    for topic, series in weekly.items():
        last12 = [v for _, v in sorted(series)[-12:]]
        if last12 and sum(last12):
            uplifts[topic] = last12[-1] / (sum(last12) / len(last12))
    uplift = max(uplifts.values(), default=1.0)
    month_end = as_of.replace(day=1)
    month_start = month_end.replace(year=month_end.year - 1)
    hours: dict[tuple[str, str], float] = {}
    count: dict[tuple[str, str], set[str]] = {}
    for r in _rows(folder, "viewing_monthly.csv"):
        if month_start.isoformat()[:7] <= r["month"] < month_end.isoformat()[:7]:
            k = (r["genre"], r["territory"])
            hours[k] = hours.get(k, 0) + float(r["viewing_hours"])
            count.setdefault(k, set()).add(r["title_id"])
    ad: dict[tuple[str, str], tuple[str, float, float]] = {}
    for r in _rows(folder, "ad_demand_weekly.csv"):
        k = (r["genre"], r["territory"])
        if r["week"] <= as_of.isoformat() and (k not in ad or r["week"] > ad[k][0]):
            ad[k] = (r["week"], float(r["fill_rate"]), float(r["cpm"]))
    per = []
    for s in slots:
        k = (s["genre"], s["territory"])
        if k not in hours or k not in ad:
            continue
        weekly_hours = hours[k] / (12 * len(count[k])) / 4.3 * uplift
        revenue = (
            weekly_hours
            * costs["impressions_per_viewing_hour"]
            * ad[k][1]
            * ad[k][2]
            / 1000
        )
        prep = (
            costs[
                "prep_cost_per_hour_cold"
                if s["tier"] == "cold"
                else "prep_cost_per_hour_warm"
            ]
            * s["dur"]
            / 60
        )
        per.append(
            {
                "title_id": s["title_id"],
                "title": s["title"],
                "genre": s["genre"],
                "weekly_hours": weekly_hours,
                "fill": ad[k][1],
                "cpm": ad[k][2],
                "revenue": revenue,
                "prep": prep,
            }
        )
    revenue = sum(p["revenue"] for p in per)
    stream = 7 * costs["stream_cost_per_channel_day"]
    cost = sum(p["prep"] for p in per) + stream
    return {
        "theme": theme["theme"],
        "rank": rank,
        "launch": [start.isoformat(), (start + timedelta(days=6)).isoformat()],
        "archive": archive,
        "rights": rights_rows,
        "schedule": {
            "enough": enough,
            "loop_minutes": loop,
            "titles": len(slots),
            "slots": slots,
            "days": [{"day": d, "blocks": b} for d, b in sorted(days.items())],
            "ad_minutes_per_hour": ad_min,
        },
        "money": {
            "uplift": uplift,
            "uplift_from": uplifts,
            "titles": per,
            "revenue": revenue,
            "cost": cost,
            "stream_cost": stream,
            "go": enough and revenue > cost,
        },
    }
