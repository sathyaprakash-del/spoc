"""Independently validate every proposed schedule before economics/approval."""

import math
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from pydantic import BaseModel

from contract.block import Block, BlockContext, BlockResult


class Input(BaseModel):
    channels: list[dict[str, Any]]
    schedule: list[dict[str, Any]]
    plans: list[dict[str, Any]]
    rights: list[dict[str, Any]]
    launch_start: date
    launch_end: date


class Output(BaseModel):
    schedule: list[dict[str, Any]]
    plans: list[dict[str, Any]]
    issues: list[str]
    summary: str


class ValidateMediaPlan(Block[Input, Output]):
    name = "validate_media_plan"
    input_model = Input
    output_model = Output

    def run(self, inputs: Input, ctx: BlockContext) -> BlockResult[Output]:
        channels = {c["channel_id"]: c for c in inputs.channels}
        if len(channels) != len(inputs.channels):
            raise ValueError("Duplicate channel IDs")
        titles = {
            str(r["title_id"]): r for r in ctx.store.query("SELECT * FROM raw.titles")
        }
        rights = {(r["title_id"], r["territory"]): r["rights"] for r in inputs.rights}
        queue = {
            (str(r["title_id"]), str(r["territory"]))
            for r in ctx.store.query("SELECT * FROM raw.rights_queue")
        }
        costs = {
            str(r["key"]): float(r["value"])
            for r in ctx.store.query("SELECT * FROM raw.costs")
        }
        by_channel: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for slot in inputs.schedule:
            if slot["channel_id"] not in channels:
                raise ValueError("Schedule has an orphan channel ID")
            by_channel[slot["channel_id"]].append(slot)
        start = datetime.combine(inputs.launch_start, datetime.min.time())
        end = datetime.combine(
            inputs.launch_end + timedelta(days=1), datetime.min.time()
        )
        clean, plans, issues = [], [], []
        original_plans = {p["channel_id"]: p for p in inputs.plans}
        for cid, ch in channels.items():
            rows = by_channel[cid]
            errors = []
            clock = start
            previous: dict[str, datetime] = {}
            episodes: dict[str, int] = {}
            for i, slot in enumerate(rows):
                tid = slot["title_id"]
                if (
                    tid not in titles
                    or tid not in ch["title_ids"]
                    or (tid, ch["territory"]) not in queue
                    or rights.get((tid, ch["territory"])) != "cleared"
                ):
                    errors.append("Unknown, unselected, unqueued or uncleared title")
                    continue
                if not all(
                    re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", slot[k])
                    for k in ("start_ts", "end_ts")
                ):
                    errors.append("Timestamps must be local minute precision")
                    continue
                a, b = (
                    datetime.fromisoformat(slot["start_ts"]),
                    datetime.fromisoformat(slot["end_ts"]),
                )
                t = titles[tid]
                minutes = float(t["duration_min"]) + costs[
                    "ad_minutes_per_hour"
                ] * math.ceil(float(t["duration_min"]) / 60)
                expected = min(a + timedelta(minutes=minutes), end)
                if (
                    a != clock
                    or a < start
                    or b <= a
                    or b > end
                    or b != expected
                    or (b < a + timedelta(minutes=minutes) and i != len(rows) - 1)
                ):
                    errors.append(
                        "Gap, overlap, nonpositive/wrong slot or nonfinal truncation"
                    )
                if tid in previous and a - previous[tid] < timedelta(hours=24):
                    errors.append("Title repeats within 24 hours")
                previous[tid] = a
                sid = str(t.get("series_id") or "")
                if sid:
                    catalogue = sorted(
                        int(x["episode_no"])
                        for x in titles.values()
                        if x.get("series_id") == sid
                    )
                    episode = int(t["episode_no"])
                    last = episodes.get(sid)
                    next_ep = next(
                        (n for n in catalogue if last is not None and n > last), 1
                    )
                    if last is None:
                        next_ep = 1
                    if episode != next_ep:
                        errors.append(
                            "Episode order/restart violates catalogue sequence"
                        )
                    episodes[sid] = episode
                clock = b
            if not rows or clock != end:
                errors.append("No complete seven-day schedule")
            p = dict(
                original_plans.get(
                    cid, {"channel_id": cid, "slot_hours": 0, "reason": "No plan"}
                )
            )
            p["feasible"] = not errors
            if errors:
                p["reason"] = "; ".join(sorted(set(errors)))
                issues.append(f"{cid}: {p['reason']}")
            else:
                clean.extend(rows)
            plans.append(p)
        return ctx.result(
            Output(
                schedule=clean,
                plans=plans,
                issues=issues,
                summary=f"Validated {len(plans)} plans; {len(issues)} held",
            )
        )
