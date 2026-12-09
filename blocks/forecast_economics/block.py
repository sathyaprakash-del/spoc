"""forecast_economics: revenue, cost and a go or no-go for each channel.

Fixed formulas:
  mean monthly hours of a genre in a territory = sum of viewing_hours over the 12 months for
      the titles of that genre in the territory / (12 x number of those titles); a missing
      month counts as 0. A title uses its real (inferred) genre.
  expected weekly hours per title = that mean / 4.3 x trend uplift
  revenue = sum of weekly hours x impressions_per_viewing_hour x fill rate x CPM / 1000,
      using each genre's latest fill rate and CPM in the territory
  cost    = prep cost per hour (by storage tier) x duration_min / 60 per title, once, plus
      7 x stream_cost_per_channel_day
Go when the schedule works (at least 24 hours of slots) and revenue is more than cost.
"""

from __future__ import annotations

from datetime import date
from math import isfinite
from typing import Literal

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult
from contract.scoring import Evidence


class ChannelIn(BaseModel):
    channel_id: str
    territory: str
    theme: str
    topic: str
    genres: list[str]
    uplift: float
    title_ids: list[str]
    event_ids: list[str] = []


class PlanIn(BaseModel):
    channel_id: str
    feasible: bool
    slot_hours: float
    reason: str


class ForecastInput(BaseModel):
    as_of_date: date
    channels: list[ChannelIn]
    plans: list[PlanIn]


class ChannelResult(BaseModel):
    """One record of type "channels" in results.json."""

    channel_id: str
    territory: str
    theme: str
    topic: str
    title_ids: list[str]
    decision: Literal["go", "no_go"]
    revenue: float
    cost: float
    uplift: float
    slot_hours: float
    reason: str
    evidence: list[Evidence]
    economics: list[dict[str, str | float]] = []
    stream_cost: float = 0.0


class ForecastOutput(BaseModel):
    results: list[ChannelResult]
    go: int
    summary: str


class ForecastSettings(BaseModel):
    months: int = Field(default=12, ge=1)
    weeks_per_month: float = Field(default=4.3, gt=0)
    channel_days: int = Field(default=7, ge=1)
    min_margin: float = Field(default=0.0, ge=0)
    require_schedule: bool = True


class ForecastEconomics(Block[ForecastInput, ForecastOutput]):
    name = "forecast_economics"
    input_model = ForecastInput
    output_model = ForecastOutput
    settings_model = ForecastSettings

    def run(
        self, inputs: ForecastInput, ctx: BlockContext
    ) -> BlockResult[ForecastOutput]:
        s = ForecastSettings.model_validate(ctx.settings)
        costs = {
            str(r["key"]): float(r["value"])
            for r in ctx.store.query("SELECT key, value FROM raw.costs")
        }
        month_end = inputs.as_of_date.replace(day=1)
        month_start = month_end.replace(year=month_end.year - 1)
        window = (
            f"CAST(v.month || '-01' AS DATE) >= DATE '{month_start}' "
            f"AND CAST(v.month || '-01' AS DATE) < DATE '{month_end}'"
        )
        mean_monthly = {
            (str(r["genre"]), str(r["territory"])): float(r["mean_monthly"])
            for r in ctx.store.query(
                "SELECT g.genre AS genre, v.territory AS territory, "
                f"sum(v.viewing_hours) / ({int(s.months)} * count(DISTINCT v.title_id)) AS mean_monthly "
                "FROM raw.viewing_monthly v JOIN clean.title_genre g ON g.title_id = v.title_id "
                f"WHERE {window} GROUP BY g.genre, v.territory"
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
        info = {
            str(r["title_id"]): r
            for r in ctx.store.query(
                "SELECT t.title_id, t.duration_min, t.storage_tier, g.genre AS genre "
                "FROM raw.titles t JOIN clean.title_genre g ON g.title_id = t.title_id"
            )
        }
        trend_weeks: dict[tuple[str, str], list[str]] = {}
        for row in ctx.store.query(
            "SELECT topic, territory, week FROM raw.trends_weekly"
        ):
            if str(row["week"])[:10] <= inputs.as_of_date.isoformat():
                key = (str(row["topic"]), str(row["territory"]))
                trend_weeks.setdefault(key, []).append(str(row["week"])[:10])
        ad_weeks = {
            (str(r["genre"]), str(r["territory"])): str(r["week"])[:10]
            for r in ctx.store.query("SELECT genre, territory, week FROM kpi.ad_latest")
        }
        plans = {p.channel_id: p for p in inputs.plans}
        results: list[ChannelResult] = []
        for ch in inputs.channels:
            revenue = 0.0
            prep = 0.0
            missing = 0
            breakdown: list[dict[str, str | float]] = []
            for tid in sorted(set(ch.title_ids)):
                t = info.get(tid)
                if t is None:
                    missing += 1
                    continue
                genre = str(t["genre"])
                if (genre, ch.territory) not in mean_monthly or (
                    genre,
                    ch.territory,
                ) not in ad:
                    missing += 1
                    continue
                mean = mean_monthly[(genre, ch.territory)]
                fill, cpm = ad[(genre, ch.territory)]
                if not all(isfinite(v) and v >= 0 for v in (mean, fill, cpm)):
                    missing += 1
                    continue
                weekly = mean / s.weeks_per_month * ch.uplift
                title_revenue = (
                    weekly * costs["impressions_per_viewing_hour"] * fill * cpm / 1000
                )
                revenue += title_revenue
                rate = costs[
                    "prep_cost_per_hour_cold"
                    if str(t["storage_tier"]) == "cold"
                    else "prep_cost_per_hour_warm"
                ]
                prep += rate * float(t["duration_min"]) / 60
                breakdown.append(
                    {
                        "title_id": tid,
                        "genre": genre,
                        "mean_monthly_hours": mean,
                        "expected_weekly_hours": weekly,
                        "fill_rate": fill,
                        "cpm_usd": cpm,
                        "revenue_usd": title_revenue,
                        "prep_cost_usd": rate * float(t["duration_min"]) / 60,
                    }
                )
            cost = prep + s.channel_days * costs["stream_cost_per_channel_day"]
            plan = plans.get(ch.channel_id)
            feasible = (
                bool(plan and plan.feasible) or not s.require_schedule
            ) and missing == 0
            profitable = revenue > cost * (1 + s.min_margin)
            decision: Literal["go", "no_go"] = (
                "go" if feasible and profitable else "no_go"
            )
            if not feasible:
                reason = (
                    "missing or invalid catalogue/viewing/ad inputs"
                    if missing
                    else (plan.reason if plan else "no schedule was built")
                )
            elif not profitable:
                reason = f"revenue {revenue:,.0f} does not beat cost {cost:,.0f}"
            else:
                ratio = f"x{revenue / cost:.2f}" if cost else "zero cost"
                reason = f"revenue {revenue:,.0f} beats cost {cost:,.0f} ({ratio}) and the schedule works"
            weeks = sorted(set(trend_weeks.get((ch.topic, ch.territory), [])))[-12:]
            evidence = [
                *[
                    Evidence(
                        source="trends_weekly.csv", id=f"{ch.topic}|{ch.territory}|{w}"
                    )
                    for w in weeks
                ],
                *[Evidence(source="events.csv", id=e) for e in ch.event_ids],
                *[Evidence(source="titles.csv", id=t) for t in ch.title_ids],
                *[
                    Evidence(
                        source="ad_demand_weekly.csv",
                        id=f"{g}|{ch.territory}|{ad_weeks[(g, ch.territory)]}",
                    )
                    for g in ch.genres
                    if (g, ch.territory) in ad_weeks
                ],
            ]
            results.append(
                ChannelResult(
                    channel_id=ch.channel_id,
                    territory=ch.territory,
                    theme=ch.theme,
                    topic=ch.topic,
                    title_ids=ch.title_ids,
                    decision=decision,
                    revenue=round(revenue, 2),
                    cost=round(cost, 2),
                    uplift=round(ch.uplift, 4),
                    slot_hours=plan.slot_hours if plan else 0.0,
                    reason=reason,
                    evidence=evidence,
                    economics=breakdown,
                    stream_cost=s.channel_days * costs["stream_cost_per_channel_day"],
                )
            )
            ctx.decide(ch.channel_id, decision, reason)
            if missing:
                ctx.note(
                    f"{ch.channel_id}: {missing} titles not found in the catalogue"
                )
        go = sum(1 for r in results if r.decision == "go")
        summary = f"{go} go, {len(results) - go} no_go of {len(results)} channels"
        ctx.note(summary)
        return ctx.result(ForecastOutput(results=results, go=go, summary=summary))
