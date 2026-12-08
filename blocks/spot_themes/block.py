"""spot_themes: propose channel themes for territories where a topic is trending.

A theme is a topic that is trending in a territory (latest weekly search interest divided
by its 12-week mean at or above `min_uplift`). Its genres and year range come from the
topic table. Events in the territory that mention the topic, and the ad demand
(fill rate x CPM) for its genres, are attached as the reasons to act.
"""

from __future__ import annotations

from datetime import date, timedelta

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult


class SpotThemesInput(BaseModel):
    as_of_date: date


class Theme(BaseModel):
    theme_id: str
    territory: str
    topic: str
    genres: list[str]
    year_from: int
    year_to: int
    uplift: float
    latest: float
    mean_window: float
    event_ids: list[str]
    reason: str
    ad_demand: dict[str, float]


class SpotThemesOutput(BaseModel):
    themes: list[Theme]
    considered: int
    summary: str


class SpotThemesSettings(BaseModel):
    min_uplift: float = Field(default=1.5, gt=0)
    event_window_days: int = Field(default=60, ge=0)


class SpotThemes(Block[SpotThemesInput, SpotThemesOutput]):
    name = "spot_themes"
    input_model = SpotThemesInput
    output_model = SpotThemesOutput
    settings_model = SpotThemesSettings

    def run(
        self, inputs: SpotThemesInput, ctx: BlockContext
    ) -> BlockResult[SpotThemesOutput]:
        settings = SpotThemesSettings.model_validate(ctx.settings)
        genres_of: dict[str, list[str]] = {}
        years_of: dict[str, tuple[int, int]] = {}
        for r in ctx.store.query(
            "SELECT topic, genre, year_from, year_to FROM raw.topics ORDER BY topic, genre"
        ):
            topic = str(r["topic"])
            if str(r["genre"]) not in genres_of.setdefault(topic, []):
                genres_of[topic].append(str(r["genre"]))
            old = years_of.get(topic, (int(r["year_from"]), int(r["year_to"])))
            years_of[topic] = (
                min(old[0], int(r["year_from"])),
                max(old[1], int(r["year_to"])),
            )
        ad = {
            (str(r["genre"]), str(r["territory"])): float(r["fill_rate"])
            * float(r["cpm"])
            for r in ctx.store.query(
                "SELECT genre, territory, fill_rate, cpm FROM kpi.ad_latest"
            )
        }
        events = ctx.store.query(
            "SELECT event_id, CAST(date AS DATE) AS date, territory, kind, related_topic FROM raw.events"
        )
        trending = ctx.store.query(
            "SELECT topic, territory, latest, mean_window, uplift FROM kpi.topic_uplift "
            f"WHERE uplift >= {float(settings.min_uplift)} ORDER BY uplift DESC, topic, territory"
        )
        considered = int(
            ctx.store.query("SELECT count(*) AS n FROM kpi.topic_uplift")[0]["n"]
        )
        earliest = inputs.as_of_date - timedelta(days=settings.event_window_days)
        themes: list[Theme] = []
        for r in trending:
            topic, terr = str(r["topic"]), str(r["territory"])
            if topic not in genres_of:
                ctx.note(
                    f"{topic}: trending in {terr} but not in the topic table, skipped"
                )
                continue
            genres = genres_of[topic]
            matching = [
                str(e["event_id"])
                for e in events
                if str(e["territory"]) == terr
                and str(e["related_topic"] or "") == topic
                and e["date"] is not None
                and earliest <= e["date"] <= inputs.as_of_date
            ]
            uplift = float(r["uplift"])
            reason = f"search interest is {uplift:.2f}x its 12-week mean"
            if matching:
                reason += f"; event {', '.join(matching)} in {terr}"
            themes.append(
                Theme(
                    theme_id=f"{terr}:{topic}",
                    territory=terr,
                    topic=topic,
                    genres=genres,
                    year_from=years_of[topic][0],
                    year_to=years_of[topic][1],
                    uplift=uplift,
                    latest=float(r["latest"]),
                    mean_window=float(r["mean_window"]),
                    event_ids=matching,
                    reason=reason,
                    ad_demand={g: round(ad.get((g, terr), 0.0), 2) for g in genres},
                )
            )
            ctx.decide(f"{terr}:{topic}", "theme", reason)
        summary = f"{len(themes)} themes from {considered} topic/territory pairs (min uplift {settings.min_uplift})"
        ctx.note(summary)
        return ctx.result(
            SpotThemesOutput(themes=themes, considered=considered, summary=summary)
        )
