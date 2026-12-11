"""recommend_outlook: the best week next month and next quarter for each trending theme,
and the titles to run in it.

Two calendar windows come from outlook_weeks: next month (the month after the launch week's
month) and next quarter (the quarter after its quarter); a week belongs to a window when it
starts inside it. For every topic and territory whose forecast uplift reaches `min_uplift`
in a week of either window:

  1. titles: rights-queue pairs in the territory whose real (inferred) genre is one of the
     topic's genres and whose year is in the topic's range
  2. contract: only titles `cleared` for that exact week (from that week's rights step);
     unclear and not_cleared titles are never recommended
  3. content: their slots must add up to at least `min_slot_minutes` (the 24-hour
     no-repeat rule); slot = duration_min + ad_minutes_per_hour x ceil(duration_min / 60)
  4. money: the launch-week formulas with the forecast uplift instead of today's:
       weekly hours per title = genre mean monthly hours / 4.3 x forecast uplift
       revenue = sum of weekly hours x impressions_per_viewing_hour x fill x CPM / 1000
       cost    = prep cost per hour (by storage tier) x duration_min / 60 per title, once,
                 plus 7 x stream_cost_per_channel_day
     with each genre's latest known fill rate and CPM (there is no future ad data)
  5. the week with the highest profit (revenue - cost > 0) in next month is the month
     pick, in next quarter the quarter pick; titles are listed by expected revenue, warm
     before cold on a tie.

Nothing is written or sent: this is advice for the programming head.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult
from contract.scoring import Evidence


class ForecastIn(BaseModel):
    topic: str
    territory: str
    week: int
    week_start: date
    week_end: date
    predicted_uplift: float
    drivers: list[str] = []


class RightsIn(BaseModel):
    title_id: str
    territory: str
    rights: str
    clause_refs: list[str] = []


class RecommendOutlookInput(BaseModel):
    as_of_date: date
    forecasts: list[ForecastIn]
    month_start: date
    month_end: date
    quarter_start: date
    quarter_end: date
    rights_w01: list[RightsIn]
    rights_w02: list[RightsIn]
    rights_w03: list[RightsIn]
    rights_w04: list[RightsIn]
    rights_w05: list[RightsIn]
    rights_w06: list[RightsIn]
    rights_w07: list[RightsIn]
    rights_w08: list[RightsIn]
    rights_w09: list[RightsIn]
    rights_w10: list[RightsIn]
    rights_w11: list[RightsIn]
    rights_w12: list[RightsIn]
    rights_w13: list[RightsIn]
    rights_w14: list[RightsIn]
    rights_w15: list[RightsIn]
    rights_w16: list[RightsIn]
    rights_w17: list[RightsIn]
    rights_w18: list[RightsIn]
    rights_w19: list[RightsIn]
    rights_w20: list[RightsIn]
    rights_w21: list[RightsIn]
    rights_w22: list[RightsIn]
    rights_w23: list[RightsIn]
    rights_w24: list[RightsIn]
    rights_w25: list[RightsIn]
    rights_w26: list[RightsIn]


class TitlePick(BaseModel):
    title_id: str
    year: int
    genre: str
    duration_min: int
    storage_tier: str
    expected_weekly_hours: float
    revenue: float
    prep_cost: float
    clause_refs: list[str]


class Recommendation(BaseModel):
    topic: str
    territory: str
    horizon: Literal["month", "quarter"]
    decision: Literal["recommend", "skip"]
    week: int | None
    week_start: date | None
    week_end: date | None
    predicted_uplift: float
    drivers: list[str]
    revenue: float
    cost: float
    profit: float
    slot_hours: float
    titles: list[TitlePick]
    reason: str
    evidence: list[Evidence]


class WeekStatus(BaseModel):
    """One week for one theme forecast to trend at some point: can it run that week?"""

    topic: str
    territory: str
    week: int
    week_start: date
    week_end: date
    predicted_uplift: float
    cleared_titles: int
    slot_hours: float
    revenue: float
    cost: float
    status: Literal["available", "not_trending", "blocked"]
    reason: str


class RecommendOutlookOutput(BaseModel):
    recommendations: list[Recommendation]
    week_status: list[WeekStatus]
    recommended: int
    summary: str


class RecommendOutlookSettings(BaseModel):
    min_uplift: float = Field(default=1.5, gt=0)
    min_slot_minutes: int = Field(default=1440, ge=0)
    max_titles_listed: int = Field(default=20, ge=1)
    months: int = Field(default=12, ge=1)
    weeks_per_month: float = Field(default=4.3, gt=0)
    channel_days: int = Field(default=7, ge=1)


class WeekOption(BaseModel):
    week: int
    start: date
    end: date
    uplift: float
    drivers: list[str]
    revenue: float
    cost: float
    slot_minutes: float
    titles: list[TitlePick]
    problem: str


class RecommendOutlook(Block[RecommendOutlookInput, RecommendOutlookOutput]):
    name = "recommend_outlook"
    input_model = RecommendOutlookInput
    output_model = RecommendOutlookOutput
    settings_model = RecommendOutlookSettings

    def run(
        self, inputs: RecommendOutlookInput, ctx: BlockContext
    ) -> BlockResult[RecommendOutlookOutput]:
        s = RecommendOutlookSettings.model_validate(ctx.settings)
        costs = {
            str(r["key"]): float(r["value"])
            for r in ctx.store.query("SELECT key, value FROM raw.costs")
        }
        month_end = inputs.as_of_date.replace(day=1)
        month_start = month_end.replace(year=month_end.year - 1)
        mean_monthly = {
            (str(r["genre"]), str(r["territory"])): float(r["mean_monthly"])
            for r in ctx.store.query(
                "SELECT g.genre AS genre, v.territory AS territory, "
                f"sum(v.viewing_hours) / ({int(s.months)} * count(DISTINCT v.title_id)) AS mean_monthly "
                "FROM raw.viewing_monthly v JOIN clean.title_genre g ON g.title_id = v.title_id "
                f"WHERE CAST(v.month || '-01' AS DATE) >= DATE '{month_start}' "
                f"AND CAST(v.month || '-01' AS DATE) < DATE '{month_end}' "
                "GROUP BY g.genre, v.territory"
            )
        }
        ad = {
            (str(r["genre"]), str(r["territory"])): (
                float(r["fill_rate"]),
                float(r["cpm"]),
            )
            for r in ctx.store.query(
                "SELECT genre, territory, fill_rate, cpm FROM kpi.ad_latest"
            )
        }
        titles = {
            str(r["title_id"]): r
            for r in ctx.store.query(
                "SELECT t.title_id, t.year, t.duration_min, t.storage_tier, g.genre AS genre "
                "FROM raw.titles t JOIN clean.title_genre g ON g.title_id = t.title_id"
            )
        }
        queue: dict[str, list[str]] = {}
        for r in ctx.store.query("SELECT title_id, territory FROM raw.rights_queue"):
            queue.setdefault(str(r["territory"]), []).append(str(r["title_id"]))
        topics: dict[str, tuple[set[str], int, int]] = {}
        for r in ctx.store.query(
            "SELECT topic, genre, year_from, year_to FROM raw.topics"
        ):
            g, lo, hi = topics.get(str(r["topic"]), (set(), 9999, 0))
            g.add(str(r["genre"]))
            topics[str(r["topic"])] = (
                g,
                min(lo, int(r["year_from"])),
                max(hi, int(r["year_to"])),
            )
        weekly_rights: dict[int, dict[tuple[str, str], RightsIn]] = {}
        for k in range(1, 27):
            rows: list[RightsIn] = getattr(inputs, f"rights_w{k:02d}")
            weekly_rights[k] = {(r.title_id, r.territory): r for r in rows}
        ad_minutes = costs.get("ad_minutes_per_hour", 0.0)
        stream = s.channel_days * costs.get("stream_cost_per_channel_day", 0.0)

        def option(f: ForecastIn) -> WeekOption:
            genres, lo, hi = topics.get(f.topic, (set(), 0, -1))
            rights = weekly_rights.get(f.week, {})
            picks: list[TitlePick] = []
            slot = 0.0
            for tid in sorted(set(queue.get(f.territory, []))):
                t = titles.get(tid)
                if t is None or str(t["genre"]) not in genres:
                    continue
                if not lo <= int(t["year"]) <= hi:
                    continue
                r = rights.get((tid, f.territory))
                if r is None or r.rights != "cleared":
                    continue
                genre = str(t["genre"])
                if (genre, f.territory) not in mean_monthly or (
                    genre,
                    f.territory,
                ) not in ad:
                    continue
                fill, cpm = ad[(genre, f.territory)]
                hours = (
                    mean_monthly[(genre, f.territory)]
                    / s.weeks_per_month
                    * f.predicted_uplift
                )
                rev = (
                    hours
                    * costs.get("impressions_per_viewing_hour", 0.0)
                    * fill
                    * cpm
                    / 1000
                )
                rate = costs.get(
                    "prep_cost_per_hour_cold"
                    if str(t["storage_tier"]) == "cold"
                    else "prep_cost_per_hour_warm",
                    0.0,
                )
                dur = int(t["duration_min"])
                slot += dur + ad_minutes * math.ceil(dur / 60)
                picks.append(
                    TitlePick(
                        title_id=tid,
                        year=int(t["year"]),
                        genre=genre,
                        duration_min=dur,
                        storage_tier=str(t["storage_tier"]),
                        expected_weekly_hours=round(hours, 2),
                        revenue=round(rev, 2),
                        prep_cost=round(rate * dur / 60, 2),
                        clause_refs=r.clause_refs,
                    )
                )
            revenue = sum(p.revenue for p in picks)
            cost = sum(p.prep_cost for p in picks) + stream
            avoid = [d[len("avoid: ") :] for d in f.drivers if d.startswith("avoid: ")]
            if avoid:
                problem = f"this genre should be avoided this week ({avoid[0]})"
            elif not picks:
                problem = "no matching title is cleared for this week"
            elif slot < s.min_slot_minutes:
                problem = f"only {slot / 60:.1f} h of cleared slots (needs {s.min_slot_minutes / 60:.0f} h)"
            elif revenue <= cost:
                problem = f"revenue {revenue:,.0f} does not beat cost {cost:,.0f}"
            else:
                problem = ""
            picks.sort(key=lambda p: (-p.revenue, p.storage_tier != "warm", p.title_id))
            return WeekOption(
                week=f.week,
                start=f.week_start,
                end=f.week_end,
                uplift=f.predicted_uplift,
                drivers=f.drivers,
                revenue=round(revenue, 2),
                cost=round(cost, 2),
                slot_minutes=slot,
                titles=picks,
                problem=problem,
            )

        windows = {
            "month": (inputs.month_start, inputs.month_end),
            "quarter": (inputs.quarter_start, inputs.quarter_end),
        }

        def in_window(f: ForecastIn | WeekOption, horizon: str) -> bool:
            lo_d, hi_d = windows[horizon]
            start = f.week_start if isinstance(f, ForecastIn) else f.start
            return lo_d <= start <= hi_d

        hot: dict[tuple[str, str], list[ForecastIn]] = {}
        every: dict[tuple[str, str], list[ForecastIn]] = {}
        for f in inputs.forecasts:
            if not (in_window(f, "month") or in_window(f, "quarter")):
                continue
            every.setdefault((f.topic, f.territory), []).append(f)
            if f.predicted_uplift >= s.min_uplift:
                hot.setdefault((f.topic, f.territory), []).append(f)

        statuses: list[WeekStatus] = []
        for key in sorted(hot):
            for f in sorted(every[key], key=lambda x: x.week):
                o = option(f)
                trending = f.predicted_uplift >= s.min_uplift
                status: Literal["available", "not_trending", "blocked"] = (
                    "not_trending"
                    if not trending
                    else ("blocked" if o.problem else "available")
                )
                statuses.append(
                    WeekStatus(
                        topic=f.topic,
                        territory=f.territory,
                        week=f.week,
                        week_start=f.week_start,
                        week_end=f.week_end,
                        predicted_uplift=round(f.predicted_uplift, 4),
                        cleared_titles=len(o.titles),
                        slot_hours=round(o.slot_minutes / 60, 2),
                        revenue=o.revenue,
                        cost=o.cost,
                        status=status,
                        reason=(
                            f"forecast uplift {f.predicted_uplift:.2f} is below {s.min_uplift}"
                            if not trending
                            else (
                                o.problem
                                or "trending, enough cleared titles, profitable"
                            )
                        ),
                    )
                )

        recs: list[Recommendation] = []
        for (topic, terr), fs in sorted(hot.items()):
            options = [option(f) for f in sorted(fs, key=lambda x: x.week)]
            for horizon in ("month", "quarter"):
                window = [o for o in options if in_window(o, horizon)]
                good = [o for o in window if not o.problem]
                if good:
                    best = max(good, key=lambda o: (o.revenue - o.cost, -o.week))
                    decision: Literal["recommend", "skip"] = "recommend"
                    reason = (
                        f"week {best.week} ({best.start} to {best.end}): forecast uplift "
                        f"{best.uplift:.2f}, {len(best.titles)} cleared titles, "
                        f"revenue {best.revenue:,.0f} beats cost {best.cost:,.0f}"
                    )
                    if best.drivers:
                        reason += "; " + ", ".join(best.drivers)
                elif window:
                    best = max(window, key=lambda o: (o.uplift, -o.week))
                    decision = "skip"
                    reason = f"trending in week {best.week} but {best.problem}"
                else:
                    continue
                pick = best if decision == "recommend" else None
                evidence = [
                    Evidence(source="topics.csv", id=topic),
                    *[
                        Evidence(source="events.csv", id=d.split()[1])
                        for d in best.drivers
                        if d.startswith("event ")
                    ],
                    *[
                        Evidence(source="contracts", id=ref)
                        for p in (pick.titles if pick else [])
                        for ref in p.clause_refs
                    ],
                    *[
                        Evidence(source="titles.csv", id=p.title_id)
                        for p in (pick.titles if pick else [])
                    ],
                ]
                recs.append(
                    Recommendation(
                        topic=topic,
                        territory=terr,
                        horizon="month" if horizon == "month" else "quarter",
                        decision=decision,
                        week=best.week if pick else None,
                        week_start=best.start if pick else None,
                        week_end=best.end if pick else None,
                        predicted_uplift=round(best.uplift, 4),
                        drivers=best.drivers,
                        revenue=best.revenue if pick else 0.0,
                        cost=best.cost if pick else 0.0,
                        profit=round(best.revenue - best.cost, 2) if pick else 0.0,
                        slot_hours=round(best.slot_minutes / 60, 2) if pick else 0.0,
                        titles=best.titles[: s.max_titles_listed] if pick else [],
                        reason=reason,
                        evidence=evidence,
                    )
                )
                ctx.decide(f"{topic}|{terr}|{horizon}", decision, reason)
        recs.sort(
            key=lambda r: (r.horizon != "month", r.decision != "recommend", -r.profit)
        )
        n = sum(1 for r in recs if r.decision == "recommend")
        summary = (
            f"{n} recommended week picks ({sum(1 for r in recs if r.decision == 'recommend' and r.horizon == 'month')} "
            f"next month, {sum(1 for r in recs if r.decision == 'recommend' and r.horizon == 'quarter')} next quarter) "
            f"from {len(hot)} forecast-trending topic/territory pairs"
        )
        ctx.note(summary)
        return ctx.result(
            RecommendOutlookOutput(
                recommendations=recs,
                week_status=statuses,
                recommended=n,
                summary=summary,
            )
        )
