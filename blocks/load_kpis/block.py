"""load_kpis: raw viewing, trend and ad tables into clean and KPI tables.

Builds, inside the store:
  kpi.viewing_genre_month   viewing hours by (catalogue) genre, territory and month
  clean.ad_weekly           ad fill rate and CPM by genre, territory and week
  kpi.ad_latest             the latest week on or before as_of_date, per genre and territory
  kpi.topic_uplift          per topic and territory: latest week's interest, the mean of the
                            last 12 weeks (latest included) and the ratio of the two
Weeks after as_of_date are ignored: they are in the future.
"""

from __future__ import annotations

from datetime import date, timedelta

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult


class LoadKpisInput(BaseModel):
    """No inputs: this block starts the chain."""


class LoadKpisOutput(BaseModel):
    as_of_date: date
    launch_start: date
    launch_end: date
    topic_territory_pairs: int
    trending_pairs: int
    summary: str


class LoadKpisSettings(BaseModel):
    launch_offset_days: int = Field(default=7, ge=0)
    launch_days: int = Field(default=7, ge=1)
    trend_weeks: int = Field(default=12, ge=1)
    trending_threshold: float = Field(default=1.5, gt=0)
    ignore_future_weeks: bool = True


class LoadKpis(Block[LoadKpisInput, LoadKpisOutput]):
    name = "load_kpis"
    input_model = LoadKpisInput
    output_model = LoadKpisOutput
    settings_model = LoadKpisSettings

    def run(
        self, inputs: LoadKpisInput, ctx: BlockContext
    ) -> BlockResult[LoadKpisOutput]:
        settings = LoadKpisSettings.model_validate(ctx.settings)
        as_of = self._as_of(ctx)
        launch_start = as_of + timedelta(days=settings.launch_offset_days)
        launch_end = launch_start + timedelta(days=settings.launch_days - 1)
        cut = as_of.isoformat()  # a validated date, safe to put in SQL
        # weeks after as_of_date are in the future; switching this off is only for the ablation
        ad_where = f"week <= DATE '{cut}'" if settings.ignore_future_weeks else "true"
        trend_where = (
            f"CAST(week AS DATE) <= DATE '{cut}'"
            if settings.ignore_future_weeks
            else "true"
        )
        if settings.ignore_future_weeks:
            latest = as_of - timedelta(days=as_of.weekday())
            first = latest - timedelta(weeks=settings.trend_weeks - 1)
            trend_where = (
                f"CAST(week AS DATE) BETWEEN DATE '{first}' AND DATE '{latest}'"
            )

        ctx.store.write_query(
            "kpi.viewing_genre_month",
            "SELECT genre, territory, month, sum(viewing_hours) AS viewing_hours, "
            "count(DISTINCT title_id) AS titles FROM raw.viewing_monthly "
            "GROUP BY genre, territory, month ORDER BY genre, territory, month",
        )
        ctx.store.write_query(
            "clean.ad_weekly",
            "SELECT genre, territory, CAST(week AS DATE) AS week, "
            "CAST(fill_rate AS DOUBLE) AS fill_rate, CAST(cpm AS DOUBLE) AS cpm "
            "FROM raw.ad_demand_weekly",
        )
        ctx.store.write_query(
            "kpi.ad_latest",
            "SELECT genre, territory, week, fill_rate, cpm FROM ("
            "SELECT *, row_number() OVER (PARTITION BY genre, territory ORDER BY week DESC) AS rn "
            f"FROM clean.ad_weekly WHERE {ad_where}) WHERE rn = 1",
        )
        n = ctx.store.write_query(
            "kpi.topic_uplift",
            "SELECT topic, territory, max(CASE WHEN rn = 1 THEN week END) AS latest_week, "
            "max(CASE WHEN rn = 1 THEN search_interest END) AS latest, "
            "avg(search_interest) AS mean_window, count(*) AS weeks_in_window, "
            "max(CASE WHEN rn = 1 THEN search_interest END) / avg(search_interest) AS uplift FROM ("
            "SELECT topic, territory, CAST(week AS DATE) AS week, search_interest, "
            "row_number() OVER (PARTITION BY topic, territory ORDER BY CAST(week AS DATE) DESC) AS rn "
            f"FROM raw.trends_weekly WHERE {trend_where}) "
            f"WHERE rn <= {int(settings.trend_weeks)} GROUP BY topic, territory",
        )
        trending = ctx.store.query(
            f"SELECT count(*) AS n FROM kpi.topic_uplift WHERE uplift >= {float(settings.trending_threshold)}"
        )[0]["n"]
        invalid = ctx.store.query(
            f"SELECT count(*) AS n FROM kpi.topic_uplift WHERE weeks_in_window != {settings.trend_weeks} OR mean_window <= 0"
        )[0]["n"]
        if invalid:
            raise ValueError(
                "Incomplete canonical trend window or nonpositive 12-week mean"
            )
        summary = (
            f"as of {as_of}, launch week {launch_start} to {launch_end}; "
            f"{n} topic/territory pairs, {trending} trending (uplift >= {settings.trending_threshold})"
        )
        ctx.note(summary)
        return ctx.result(
            LoadKpisOutput(
                as_of_date=as_of,
                launch_start=launch_start,
                launch_end=launch_end,
                topic_territory_pairs=n,
                trending_pairs=int(trending),
                summary=summary,
            )
        )

    @staticmethod
    def _as_of(ctx: BlockContext) -> date:
        raw = ctx.store.meta.get("as_of_date")
        if raw:
            return date.fromisoformat(str(raw))
        raise ValueError("meta.json must provide as_of_date; no inferred dataset clock")
