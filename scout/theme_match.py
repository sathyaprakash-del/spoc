"""Match a trend theme to old archive titles: films and shows only, never anything new.

The Trends finder labels each trend with story themes, an actor and a director (scout/themes.py) and writes the top
themes to trend_themes.csv. A theme names the archive genres it points at, the story words that mark it, and the actors
of the trends that carry it. This module scores every archive title against a theme:

    actor in the title's cast       +6   (every word of the name must be in the cast list)
    a story word in the synopsis    +1 each, at most 3 (only in a genre the theme names)
    the title's genre is the theme's first genre +2, another of its genres +1

A title needs 3 points or more. Episodes of one series are one show. The same code runs in the Trends report (before
any rights check) and in the Archive pipeline (with the rights result of each title), so both give the same list.
"""

from __future__ import annotations

import re
from typing import Any

MIN_SCORE = 3
ACTOR = 6
WORD = 1
MAX_WORDS = 3
PER_KIND = 10  # movies and shows kept for each theme


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def split(text: str) -> list[str]:
    return [x.strip() for x in str(text or "").split(";") if x.strip()]


def actor_in(name: str, cast: str) -> bool:
    parts = [p for p in _words(name) if len(p) > 1]
    have = _words(cast)
    return bool(parts) and all(p in have for p in parts)


def score(
    theme: dict[str, Any], title: dict[str, Any], genre: str
) -> tuple[int, list[str]]:
    """Points and the reasons, for one archive title against one theme row of trend_themes.csv."""
    points, why = 0, []
    for name in split(theme.get("actors", "")):
        if actor_in(name, str(title.get("cast", ""))):
            points += ACTOR
            why.append(f"actor {name}")
            break
    synopsis = str(title.get("synopsis", "")).lower()
    genres = split(theme.get("archive_genres", ""))
    hits = [w for w in split(theme.get("story_words", "")) if w in synopsis]
    # Story words count only in a genre the theme points at: "record label" in a music film is not television
    if hits and (not genres or genre in genres):
        points += min(len(hits), MAX_WORDS) * WORD
        why.append("story: " + ", ".join(hits[:MAX_WORDS]))
    if genre in genres:
        points += 2 if genres.index(genre) == 0 else 1
        why.append(f"genre {genre}")
    return points, why


def show_name(title: str) -> str:
    return re.sub(r"\s+Ep\s*\d+\s*$", "", title).strip()


def _group(
    theme: dict[str, Any],
    scored: list[tuple[int, list[str], dict[str, Any], str]],
    suffix: str = "",
) -> list[dict[str, Any]]:
    """Movies and shows from scored titles: each movie alone, the episodes of a series as one show; best first."""
    movies: list[dict[str, Any]] = []
    shows: dict[str, dict[str, Any]] = {}
    for points, why, t, genre in scored:
        base = {
            "theme_rank": int(theme["rank"]),
            "theme": theme["theme"],
            "year": int(t["release_year"] or 0),
            "genre": genre,
            "cast": t.get("cast", ""),
            "language": t.get("language", ""),
        }
        text = "; ".join(why) + suffix
        if t["kind"] == "film" or not t.get("series_id"):
            movies.append(
                {**base, "kind": "movie", "key": t["title_id"], "title": t["title"], "title_ids": [t["title_id"]], "episodes": 1, "score": points, "why": text}
            )  # fmt: skip
            continue
        show = shows.get(t["series_id"])
        if show is None:
            shows[t["series_id"]] = {
                **base, "kind": "show", "key": t["series_id"], "title": show_name(t["title"]), "title_ids": [t["title_id"]],
                "episodes": 1, "score": points, "why": text, "_best": points,
            }  # fmt: skip
        else:
            show["title_ids"].append(t["title_id"])
            show["episodes"] += 1
            if points > show["_best"]:
                show.update(_best=points, score=points, why=text)
    for s in shows.values():
        s.pop("_best", None)
        s["title_ids"].sort()

    def order(r: dict[str, Any]) -> tuple[int, int, str]:
        return (-r["score"], -r["year"], r["key"])

    return (
        sorted(movies, key=order)[:PER_KIND]
        + sorted(shows.values(), key=order)[:PER_KIND]
    )


def match_theme(
    theme: dict[str, Any],
    titles: list[dict[str, Any]],
    genre_of: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """The best old movies and shows for one theme: records, best first, movies then shows each cut to PER_KIND.
    When no title reaches the bar, the newest titles of the theme's first genre are offered instead, each marked
    "genre match only": a weak match is shown as weak, never as a strong one."""
    strong: list[tuple[int, list[str], dict[str, Any], str]] = []
    weak: list[tuple[int, list[str], dict[str, Any], str]] = []
    first = (split(theme.get("archive_genres", "")) or [""])[0]
    for t in titles:
        genre = (genre_of or {}).get(t["title_id"]) or t.get("genre", "")
        points, why = score(theme, t, genre)
        if points >= MIN_SCORE:
            strong.append((points, why, t, genre))
        elif genre == first and first:
            weak.append((points, ["genre " + genre], t, genre))
    if strong:
        return _group(theme, strong)
    return _group(theme, weak, "; genre match only, no story word matched")
