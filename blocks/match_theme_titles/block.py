"""match_theme_titles: the top trend themes, matched to old archive movies and shows.

The Trends finder writes the top themes (trend_themes.csv): each has the archive genres it points at, the story words
that mark it and the actors of the trends that carry it. This block scores every archive title against each theme
(scout/theme_match.py), then adds what the pipeline already knows about each match:

- its rights: the verified decision for the territory (a show: how many of its episodes are cleared);
- its slot: the channel whose schedule already holds it, else "ready for a slot" when it is cleared, else "no slot". A
  genre-only match (no story word matched) is never offered: it stays "genre match only: not offered".

A new film is never a title here: the trends only name the theme and the actor. Nothing is scheduled by this block; a
cleared title that is not in a channel yet is flagged, so the programming head can see what could take a slot.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult
from scout.theme_match import match_theme


class MatchInput(BaseModel):
    rights: list[dict[str, Any]]
    schedule: list[dict[str, Any]]


class MatchOutput(BaseModel):
    matches: list[dict[str, Any]]
    themes: int
    summary: str


class MatchSettings(BaseModel):
    territory: str = "IN"
    max_themes: int = Field(default=10, ge=1, le=25)
    allow_invented_themes: bool = False


def rights_of(
    title_ids: list[str], rights: dict[tuple[str, str], str], territory: str
) -> tuple[str, int]:
    """(label, cleared episodes) of a movie or a show: cleared, partly cleared, not_cleared, unclear or not queued."""
    labels = [rights.get((t, territory), "") for t in title_ids]
    known = [x for x in labels if x]
    cleared = sum(1 for x in known if x == "cleared")
    if not known:
        return "not queued", 0
    if cleared == len(title_ids):
        return "cleared", cleared
    if cleared:
        return "partly cleared", cleared
    return ("unclear" if "unclear" in known else "not_cleared"), 0


class MatchThemeTitles(Block[MatchInput, MatchOutput]):
    name = "match_theme_titles"
    input_model = MatchInput
    output_model = MatchOutput
    settings_model = MatchSettings

    def run(self, inputs: MatchInput, ctx: BlockContext) -> BlockResult[MatchOutput]:
        settings = MatchSettings.model_validate(ctx.settings)
        tables = set(ctx.store.tables())
        if "raw.trend_themes" not in tables:
            note = "this data has no trend_themes: no theme to match"
            ctx.note(note)
            return ctx.result(MatchOutput(matches=[], themes=0, summary=note))
        themes = ctx.store.query(
            f'SELECT * FROM raw.trend_themes ORDER BY CAST("rank" AS INTEGER) LIMIT {settings.max_themes}'
        )
        titles = ctx.store.query("SELECT * FROM raw.titles_regional ORDER BY title_id")
        genre_of: dict[str, str] = {}
        if "clean.title_genre" in tables:
            genre_of = {
                str(r["title_id"]): str(r["genre"])
                for r in ctx.store.query(
                    "SELECT title_id, genre FROM clean.title_genre"
                )
            }
        rights = {
            (str(r["title_id"]), str(r["territory"])): str(r["rights"])
            for r in inputs.rights
        }
        slot: dict[str, str] = {}
        for s in inputs.schedule:
            slot.setdefault(str(s["title_id"]), str(s["channel_id"]))
        said = {str(t["title_id"]): str(t["synopsis"]) for t in titles}
        out: list[dict[str, Any]] = []
        for theme in themes:
            if (
                str(theme.get("origin")) == "dummy"
                and not settings.allow_invented_themes
            ):
                continue  # an invented theme is matched to archive titles only when the run opts in (demo data)
            for m in match_theme(
                {k: str(v) for k, v in theme.items()}, titles, genre_of
            ):
                label, cleared = rights_of(m["title_ids"], rights, settings.territory)
                in_channel = sorted({slot[t] for t in m["title_ids"] if t in slot})
                m.update(
                    rights=label,
                    cleared_episodes=cleared,
                    channel_id=", ".join(in_channel),
                    slot="in channel"
                    if in_channel
                    else "genre match only: not offered"
                    if "genre match only" in m["why"]
                    else "ready for a slot"
                    if label in ("cleared", "partly cleared")
                    else "no slot: rights",
                    territory=settings.territory,
                    evidence=[
                        {
                            "source": "trend_themes.csv",
                            "id": str(theme["theme"]),
                            "quote": str(theme.get("evidence", ""))[:200],
                        },
                        {
                            "source": "titles_regional.csv",
                            "id": m["title_ids"][0],
                            "quote": said.get(m["title_ids"][0], "")[:200],
                        },
                    ],
                )
                out.append(m)
        ready = sum(1 for m in out if m["slot"] == "ready for a slot")
        summary = f"{len(themes)} themes, {len(out)} old movies and shows matched, {sum(1 for m in out if m['slot'] == 'in channel')} already in a channel, {ready} cleared and ready for a slot"
        ctx.note(summary)
        return ctx.result(MatchOutput(matches=out, themes=len(themes), summary=summary))
