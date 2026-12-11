"""Adds invented trend themes (sci-fi, horror, comedy, music, family, war) to data/out/output so the report has a full top 10.

Each theme gets a row in trend_themes.csv and a few dated records in trends.csv, marked origin=dummy. Themes with a
description come first and are ranked by score, the rest follow. Run it again after `make build-out`, which rewrites
those two files. Safe to run twice: a theme already there is left alone.

    python data/dummy_themes.py [--out data/out/output]
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

# theme, genre, description, story words (taken from the genre's pool in templates/synopsis.json), score
THEMES = [
    (
        "sci-fi",
        "sci-fi",
        "Space voyages, robots and time travel stories from the archive.",
        "starship; android; galaxy; time machine; alien signal",
        47.5,
    ),
    (
        "horror",
        "horror",
        "Haunted houses, cursed places and night spirits.",
        "haunted haveli; cursed well; possessed doll; night spirit",
        46.0,
    ),
    (
        "comedy",
        "comedy",
        "Light comedies of mistaken identity, weddings and village feuds.",
        "mistaken identity; wedding mix-up; prank; neighbourly feud",
        45.0,
    ),
    (
        "music",
        "music",
        "Concert, folk and film-music stories about singers and bands.",
        "concert hall; folk singer; record label; festival stage",
        44.0,
    ),
    (
        "family",
        "family",
        "Warm family stories of festivals, grandparents and school holidays.",
        "school holidays; sibling rivalry; festival preparations; joint household",
        41.0,
    ),
    (
        "war",
        "war",
        "Frontline and border stories of soldiers and resistance.",
        "frontline trench; border outpost; bomber crew; regiment march",
        38.0,
    ),
]
DAYS = [f"2026-12-{d:02d}" for d in (2, 3, 4, 6, 7, 8, 9, 10)]


def read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), list(r)


def write(path: Path, head: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main(out: Path) -> None:
    head, themes = read(out / "trend_themes.csv")
    rhead, records = read(out / "trends.csv")
    have = {t["theme"] for t in themes}
    for name, genre, text, words, score in THEMES:
        if name in have:
            continue
        themes.append({k: "" for k in head} | {
            "region": "IN-TN", "theme": name, "description": text, "views": "0", "search": "0.0", "trending": "0",
            "articles": str(len(DAYS)), "records": str(len(DAYS)), "score": str(score), "archive_genres": genre,
            "story_words": words, "checked": "verified", "origin": "dummy",
        })  # fmt: skip
        for i, day in enumerate(DAYS):
            youtube = i % 2 == 0
            records.append({k: "" for k in rhead} | {
                "record": f"D-{name}-{i + 1}", "region": "IN-TN", "source": "youtube" if youtube else "news", "theme": name,
                "title": f"{name.capitalize()} films are in demand ({day})", "views": str(3000 * (i + 1)) if youtube else "",
                "date": day, "check": "verified", "origin": "dummy",
            })  # fmt: skip
    themes.sort(
        key=lambda t: (not t["description"], -float(t["score"] or 0))
    )  # stable: described themes first
    per_region: dict[str, int] = {}
    for rank, t in enumerate(themes, start=1):
        per_region[t["region"]] = per_region.get(t["region"], 0) + 1
        t["rank"], t["region_rank"] = str(rank), str(per_region[t["region"]])
    write(out / "trend_themes.csv", head, themes)
    write(out / "trends.csv", rhead, records)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--out", type=Path, default=Path("data/out/output"))
    main(ap.parse_args().out)
