"""build_channels: pick the cleared titles that fit each theme.

A title fits a theme when it is in the rights queue for the theme's territory, its rights
decision is `cleared`, its (real) genre is one of the theme's genres and its year is in the
theme's range. Titles are ranked by catalogue-independent popularity (viewing hours in the
territory) and capped at `max_titles`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult


class ThemeIn(BaseModel):
    theme_id: str
    territory: str
    topic: str
    genres: list[str]
    year_from: int
    year_to: int
    uplift: float
    event_ids: list[str] = []


class RightsIn(BaseModel):
    title_id: str
    territory: str
    rights: Literal["cleared", "not_cleared", "unclear"]


class BuildChannelsInput(BaseModel):
    themes: list[ThemeIn]
    rights: list[RightsIn]


class ChannelDraft(BaseModel):
    channel_id: str
    territory: str
    theme: str
    topic: str
    theme_id: str
    genres: list[str]
    uplift: float
    title_ids: list[str]
    candidates: int
    event_ids: list[str]


class BuildChannelsOutput(BaseModel):
    channels: list[ChannelDraft]
    summary: str


class BuildChannelsSettings(BaseModel):
    max_titles: int | None = Field(default=None, ge=1)
    genre_source: Literal["inferred", "catalogue"] = "inferred"


class BuildChannels(Block[BuildChannelsInput, BuildChannelsOutput]):
    name = "build_channels"
    input_model = BuildChannelsInput
    output_model = BuildChannelsOutput
    settings_model = BuildChannelsSettings

    def run(
        self, inputs: BuildChannelsInput, ctx: BlockContext
    ) -> BlockResult[BuildChannelsOutput]:
        settings = BuildChannelsSettings.model_validate(ctx.settings)
        if settings.genre_source == "inferred":
            source = "raw.titles t JOIN clean.title_genre g ON g.title_id = t.title_id"
            genre_col = "g.genre"
        else:
            source = "raw.titles t"
            genre_col = "t.genre"
        rows = ctx.store.query(
            f"SELECT t.title_id, {genre_col} AS genre, t.year, "
            "coalesce(v.hours, 0) AS popularity, v.territory AS vt "
            f"FROM {source} "
            "LEFT JOIN (SELECT title_id, territory, sum(viewing_hours) AS hours FROM raw.viewing_monthly "
            "GROUP BY title_id, territory) v ON v.title_id = t.title_id"
        )
        by_title: dict[str, tuple[str, int]] = {}
        popularity: dict[tuple[str, str], float] = {}
        for r in rows:
            by_title[str(r["title_id"])] = (str(r["genre"]), int(r["year"]))
            if r["vt"] is not None:
                popularity[(str(r["title_id"]), str(r["vt"]))] = float(r["popularity"])
        series_of: dict[str, str] = {}
        series_titles: dict[str, set[str]] = {}
        starts_at_one: set[str] = set()
        for row in ctx.store.query("SELECT * FROM raw.titles"):
            sid = str(row.get("series_id") or "")
            tid = str(row["title_id"])
            series_of[tid] = sid
            if sid:
                series_titles.setdefault(sid, set()).add(tid)
                if row.get("episode_no") is not None and int(row["episode_no"]) == 1:
                    starts_at_one.add(sid)
        cleared: dict[str, list[str]] = {}
        for p in inputs.rights:
            if p.rights == "cleared":
                cleared.setdefault(p.territory, []).append(p.title_id)
        channels: list[ChannelDraft] = []
        for i, theme in enumerate(
            sorted(inputs.themes, key=lambda t: (-t.uplift, t.theme_id)), start=1
        ):
            fit = [
                t
                for t in sorted(set(cleared.get(theme.territory, [])))
                if t in by_title
                and by_title[t][0] in theme.genres
                and theme.year_from <= by_title[t][1] <= theme.year_to
            ]
            eligible_count = len(fit)
            fit_set = set(fit)
            present_series = {series_of.get(t, "") for t in fit} - {""}
            held_series = {
                sid
                for sid in present_series
                if sid not in starts_at_one or not series_titles[sid] <= fit_set
            }
            if held_series:
                ctx.note(
                    f"{theme.theme_id}: held {len(held_series)} series with incomplete eligible episode coverage; trying the remaining pool"
                )
                fit = [t for t in fit if series_of.get(t, "") not in held_series]
            ranked = sorted(
                fit, key=lambda t: (-popularity.get((t, theme.territory), 0.0), t)
            )
            chosen = sorted(
                ranked if settings.max_titles is None else ranked[: settings.max_titles]
            )
            channels.append(
                ChannelDraft(
                    channel_id=f"CH{i:03d}",
                    territory=theme.territory,
                    theme=theme.topic,
                    topic=theme.topic,
                    theme_id=theme.theme_id,
                    genres=theme.genres,
                    uplift=theme.uplift,
                    title_ids=chosen,
                    candidates=eligible_count,
                    event_ids=theme.event_ids,
                )
            )
            ctx.decide(
                theme.theme_id,
                f"{len(chosen)} titles",
                f"{len(fit)} cleared titles fit {theme.genres} {theme.year_from}-{theme.year_to}",
            )
        summary = f"{len(channels)} channels, {sum(len(c.title_ids) for c in channels)} titles"
        ctx.note(summary)
        return ctx.result(BuildChannelsOutput(channels=channels, summary=summary))
