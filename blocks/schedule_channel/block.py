"""schedule_channel: a 7-day schedule from the channel's titles.

The schedule is one continuous run from day 1 00:00 to day 7 24:00 in local time, with no
gaps or overlaps. Titles are put in one fixed order and the order repeats; because every
title then restarts exactly one cycle after its previous start, a cycle of at least 24
hours guarantees that no title starts within 24 hours of its previous start. Series
episodes keep their episode order and start again from the first episode after the last;
episodes missing from the catalogue are skipped and logged. Only the last slot is cut
short at the end of the week.

A title's slot is duration_min + ad_minutes_per_hour x ceil(duration_min / 60) minutes.
A channel whose titles fill less than 24 hours cannot be scheduled and gets no rows.
"""

from __future__ import annotations

import math
from collections import deque
from datetime import date, datetime, timedelta

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult
from contract.scoring import Evidence


class ChannelIn(BaseModel):
    channel_id: str
    territory: str
    title_ids: list[str]


class ScheduleChannelInput(BaseModel):
    channels: list[ChannelIn]
    launch_start: date
    launch_end: date


class SlotResult(BaseModel):
    """One record of type "schedule" in results.json."""

    channel_id: str
    start_ts: str
    end_ts: str
    title_id: str
    evidence: list[Evidence]


class ChannelPlan(BaseModel):
    channel_id: str
    feasible: bool
    cycle_minutes: int
    slot_hours: float
    n_titles: int
    skipped_episodes: list[str]
    reason: str


class ScheduleChannelOutput(BaseModel):
    schedule: list[SlotResult]
    plans: list[ChannelPlan]
    summary: str


class ScheduleChannelSettings(BaseModel):
    ad_minutes_per_hour: float | None = Field(default=None, ge=0)
    min_cycle_minutes: int = Field(default=1440, ge=1)


def slot_minutes(duration_min: int, ad_minutes_per_hour: float) -> int:
    minutes = duration_min + ad_minutes_per_hour * math.ceil(duration_min / 60)
    if not math.isfinite(minutes) or minutes <= 0 or not float(minutes).is_integer():
        raise ValueError(
            "Slot duration must be positive whole minutes; fractional-minute policy needs mentor clarification"
        )
    return int(minutes)


def order_titles(titles: list[dict[str, object]]) -> list[str]:
    """One fixed cycle: films and series take turns, each series in episode order."""
    films = deque(sorted(str(t["title_id"]) for t in titles if not t["series_id"]))
    series: dict[str, list[tuple[int, str]]] = {}
    for t in titles:
        if t["series_id"]:
            series.setdefault(str(t["series_id"]), []).append(
                (int(str(t["episode_no"])), str(t["title_id"]))
            )
    streams = [
        deque(tid for _, tid in sorted(eps)) for _, eps in sorted(series.items())
    ]
    streams.insert(0, films)
    order: list[str] = []
    while any(streams):
        for stream in streams:
            if stream:
                order.append(stream.popleft())
    return order


def gaps(
    titles: list[dict[str, object]], all_episodes: dict[str, set[int]]
) -> list[str]:
    """Episodes of the channel's series that are not on the channel (missing in the catalogue)."""
    found: dict[str, set[int]] = {}
    for t in titles:
        if t["series_id"]:
            found.setdefault(str(t["series_id"]), set()).add(int(str(t["episode_no"])))
    out = []
    for sid, eps in sorted(found.items()):
        for n in range(min(eps), max(eps) + 1):
            if n not in eps:
                why = (
                    "missing from the catalogue"
                    if n not in all_episodes.get(sid, set())
                    else "not on this channel"
                )
                out.append(f"{sid} episode {n} ({why})")
    return out


class ScheduleChannel(Block[ScheduleChannelInput, ScheduleChannelOutput]):
    name = "schedule_channel"
    input_model = ScheduleChannelInput
    output_model = ScheduleChannelOutput
    settings_model = ScheduleChannelSettings

    def run(
        self, inputs: ScheduleChannelInput, ctx: BlockContext
    ) -> BlockResult[ScheduleChannelOutput]:
        settings = ScheduleChannelSettings.model_validate(ctx.settings)
        ad = settings.ad_minutes_per_hour
        if ad is None:
            rows = ctx.store.query(
                "SELECT value FROM raw.costs WHERE key = 'ad_minutes_per_hour'"
            )
            ad = float(rows[0]["value"]) if rows else 0.0
        info = {
            str(r["title_id"]): r
            for r in ctx.store.query(
                "SELECT title_id, series_id, episode_no, duration_min FROM raw.titles"
            )
        }
        all_eps: dict[str, set[int]] = {}
        for r in info.values():
            if r["series_id"] and r["episode_no"] is not None:
                all_eps.setdefault(str(r["series_id"]), set()).add(int(r["episode_no"]))
        start = datetime.combine(inputs.launch_start, datetime.min.time())
        end = datetime.combine(
            inputs.launch_end + timedelta(days=1), datetime.min.time()
        )
        schedule: list[SlotResult] = []
        plans: list[ChannelPlan] = []
        for ch in inputs.channels:
            titles = [dict(info[t]) for t in ch.title_ids if t in info]
            skipped = gaps(titles, all_eps)
            for line in skipped:
                if "missing from the catalogue" in line:
                    ctx.note(f"{ch.channel_id}: skipped {line}")
            order = order_titles(titles)
            slots = {
                t: slot_minutes(int(str(info[t]["duration_min"])), ad) for t in order
            }
            cycle = sum(slots.values())
            feasible = bool(order) and cycle >= settings.min_cycle_minutes
            reason = (
                f"cycle of {cycle / 60:.1f} h repeats over the week"
                if feasible
                else f"titles fill only {cycle / 60:.1f} h, less than {settings.min_cycle_minutes / 60:.0f} h: a title would repeat within 24 h"
            )
            plans.append(
                ChannelPlan(
                    channel_id=ch.channel_id,
                    feasible=feasible,
                    cycle_minutes=cycle,
                    slot_hours=round(cycle / 60, 3),
                    n_titles=len(order),
                    skipped_episodes=skipped,
                    reason=reason,
                )
            )
            ctx.decide(ch.channel_id, "schedule" if feasible else "no schedule", reason)
            if not feasible:
                continue
            clock = start
            i = 0
            while clock < end:
                title = order[i % len(order)]
                slot_end = min(clock + timedelta(minutes=slots[title]), end)
                schedule.append(
                    SlotResult(
                        channel_id=ch.channel_id,
                        start_ts=clock.strftime("%Y-%m-%dT%H:%M"),
                        end_ts=slot_end.strftime("%Y-%m-%dT%H:%M"),
                        title_id=title,
                        evidence=[
                            Evidence(
                                source="titles.csv",
                                id=title,
                            )
                        ],
                    )
                )
                clock = slot_end
                i += 1
        ok = sum(1 for p in plans if p.feasible)
        summary = f"{ok} of {len(plans)} channels scheduled, {len(schedule)} slots"
        ctx.note(summary)
        return ctx.result(
            ScheduleChannelOutput(schedule=schedule, plans=plans, summary=summary)
        )
