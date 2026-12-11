"""Turn the live trends in data/out/live into the trend files of data/out, in place.

    make build-out                       # rewrites the trend files in data/out
    uv run python -m scout.build_out --dir data/out --max-topics 25

data/out is the one data folder: the archive (made by data/regional_canon.py), the live trends (data/out/live,
written by `make trends`) and the trend files built here. This build leaves the archive and data/out/live as
they are and rewrites only:

1. topics.csv         a live topic becomes a row: topic, genre, year_from, year_to, and cast_member: the person's own
                      name for an actor, director or musician, else a cast name from the archive (a dummy one);
2. trends_weekly.csv  52 weeks, 15 territories per live topic: IN is the real weekly page-view interest
                      (scaled 0-100); a dataset with other territories gets a flat synthetic series for them (the Indian archive has none);
3. events.csv         only events whose kind is known: a Wikidata release date becomes `release`, a sports
                      trend becomes `sports`;
4. topic_region.csv, build_report.json, and the `live` part of meta.json.

The result is checked with the Media Studio's validator on a copy first; the files in data/out are replaced
only if it passes. The same input always gives the same output: nothing here is random or reads the network.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from contract.layout import constant_dir, find
from contract.model import Model, make_model
from scout.english import english_names, is_latin
from scout.themes import RECORD_COLUMNS, THEME_COLUMNS

WRITTEN = (
    "top_searches.csv",
    "top_trends.csv",
    "trend_themes.csv",
    "trends.csv",
    "trend_run.csv",
    "topics.csv",
    "trends_weekly.csv",
    "events.csv",
    "topic_region.csv",
    "build_report.json",
    "meta.json",
)
# a topic about one of these people names them in cast_member (the archive's cast lists are invented, so no title matches yet)
FILM_PEOPLE = {"actor", "director", "musician"}
FLAT_INTEREST = 20  # the synthetic series for territories we have no live data for
GENRES = {
    "action",
    "animation",
    "comedy",
    "crime",
    "documentary",
    "drama",
    "family",
    "horror",
    "music",
    "sci-fi",
    "war",
    "western",
}
NAME_BAD = re.compile(r"[\x00-\x1f\x7f|<>]")
NAME_STRIP = re.compile(
    r"[,\"|<>\x00-\x1f\x7f]"
)  # commas and quotes break DuckDB CSV detection
RELEASE = re.compile(r"Release date (\d{4}-\d{2}-\d{2})")


class BuildError(RuntimeError):
    pass


@dataclass
class Report:
    added: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    events_added: int = 0


def read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def canonical_weeks(as_of: date) -> list[str]:
    """The 52 Mondays the statement's trends_weekly uses: ending with the latest Monday on or before as_of."""
    latest = as_of - timedelta(days=as_of.weekday())
    return [(latest - timedelta(weeks=k)).isoformat() for k in range(51, -1, -1)]


def weekly_interest(
    weeks: list[str], views: Mapping[str, float], google: Mapping[str, float]
) -> tuple[list[int], str]:
    """The 52-week search interest of one topic, 0-100 with its own peak at 100, and where it came from.

    Google Trends' weekly curve is used for the weeks it covers (about 13 for the 3-month timeframe). Earlier weeks
    only have Wikipedia page views: they are brought to Google's level by the ratio of the two over the weeks both
    cover, so the curve has no jump where the source changes. A topic Google has too few weeks for keeps the page
    views alone."""
    overlap = [w for w in weeks if w in google and views.get(w, 0) > 0]
    if len(google) < 8 or not overlap:
        top = max(views.values()) or 1.0
        return [round(100 * views.get(w, 0) / top) for w in weeks], "wikipedia"
    ratio = sum(google[w] for w in overlap) / sum(views[w] for w in overlap)
    series = [google[w] if w in google else views.get(w, 0) * ratio for w in weeks]
    top = max(series) or 1.0
    return [round(100 * v / top) for v in series], "google_trends"


def pick_topics(
    live_dir: Path,
    weeks: list[str],
    taken: set[str],
    max_topics: int,
    report: Report,
    relevance: tuple[str, ...] = ("high", "medium"),
    passed: set[str] | None = None,
) -> tuple[
    list[dict[str, Any]],
    dict[str, dict[str, int]],
    list[dict[str, str]],
    dict[str, str],
]:
    """The live topics that can become pipeline topics, their weekly views, and the events that cite them."""
    topics = {t["topic_id"]: t for t in read(live_dir / "trend_topics.csv")}
    events = read(live_dir / "trend_events.csv")
    sources = {s["source_id"]: s for s in read(live_dir / "trend_sources.csv")}
    history: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for h in read(live_dir / "trend_weekly_history.csv"):
        history[h["topic_id"]][h["week"]] += int(
            float(h["views"])
        )  # languages of one topic add up

    if passed is not None:
        # only the trends the evidence check let through
        for e in events:
            if e["event_id"] not in passed and e["topic_id"] in topics:
                report.skipped.append(
                    (
                        topics[e["topic_id"]]["canonical_name"],
                        "the evidence check rejected it",
                    )
                )
        events = [e for e in events if e["event_id"] in passed]
    ranked = sorted(events, key=lambda e: -float(e["trend_score"]))
    chosen: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for e in ranked:
        t = topics.get(e["topic_id"])
        if t is None or e["topic_id"] in seen_ids:
            continue
        # no commas or quotes: DuckDB's CSV reader sniffs the quote character from the first rows, and the
        # generated files have none, so a quoted name further down would break the load of the whole file
        name = " ".join(t["canonical_name"].replace(",", " ").replace('"', " ").split())
        why = ""
        if t["film_relevance"] not in relevance:
            why = f"film relevance is not {' or '.join(relevance)}"
        elif t["archive_genre"] not in GENRES:
            why = "no archive genre"
        elif not (
            1950
            <= int(float(t["archive_year_from"] or 0))
            <= int(float(t["archive_year_to"] or 0))
            <= 2025
        ):
            why = "no usable archive years"
        elif not name or len(name) > 60 or NAME_BAD.search(name):
            why = "the name is empty, too long or has markup"
        elif name.lower() in taken:
            why = "a topic with this name already exists"
        elif (
            set(history.get(e["topic_id"], {})) != set(weeks)
            or max(history[e["topic_id"]].values(), default=0) == 0
        ):
            why = "its 52-week history does not cover the weeks of this dataset (rerun make trends)"
        if why:
            report.skipped.append((name or e["topic_id"], why))
            continue
        seen_ids.add(e["topic_id"])
        taken.add(name.lower())
        chosen.append(
            {
                "topic": name,
                "genre": t["archive_genre"],
                "year_from": int(float(t["archive_year_from"])),
                "year_to": int(float(t["archive_year_to"])),
                "cast_member": t["canonical_name"]
                if t.get("person_type") in FILM_PEOPLE
                else "",
                "_id": e["topic_id"],
                "_language": e.get("language_code", ""),
                "_score": float(e.get("trend_score") or 0),
                "_growth": float(e.get("growth_percentage") or 0),
                "_views": float(e.get("recent_views") or 0),
                "_names": [t["canonical_name"], *_aliases(t.get("aliases", ""))],
                "_region": e.get("region_code", "") or "IN",
            }
        )
        if len(chosen) >= max_topics:
            break
    return (
        chosen,
        history,
        events,
        {
            i: s["article_title"]
            for i, s in sources.items()
            if s["source_type"] == "wikidata"
        },
    )


def checked_ids(live_dir: Path, events: list[dict[str, str]]) -> set[str] | None:
    """Event ids that passed the evidence check, if a check was run on these very events (else None)."""
    path = live_dir / "check_report.json"
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    stamp = max((e["detected_at"] for e in events), default="")
    if saved.get("collected_at") != stamp or not saved.get("checked_at"):
        return None
    return {str(i) for i in saved.get("passed_event_ids", [])}


TREND_RUN_COLUMNS = [
    "run_id", "status", "collected_at", "checked_at", "built_at", "events_found", "events_passed",
    "events_rejected", "topics_built", "events_built", "min_state_confidence",
]  # fmt: skip


def _aliases(raw: str) -> list[str]:
    try:
        return [str(a) for a in json.loads(raw or "[]")]
    except ValueError:
        return []


def top_search_hit(
    snapshots: list[dict[str, str]], names: list[str]
) -> tuple[str, str]:
    """("IN-TN #3", "1000+") for the best place a topic holds on Google's trending-now lists of the latest day, else ("", "")."""
    if not snapshots:
        return "", ""
    day = max(s["snapshot_date"] for s in snapshots)
    wanted = [n.lower() for n in names if len(n) >= 4]
    hits = [
        s for s in snapshots
        if s["snapshot_date"] == day and any(n in f"{s['query']} {s['news_title']}".lower() for n in wanted)
    ]  # fmt: skip
    if not hits:
        return "", ""
    best = min(hits, key=lambda s: int(s["rank"] or 99))
    return f"{best['list_region']} #{best['rank']}", best["approx_traffic"]


def top_trends(
    chosen: list[dict[str, Any]], live_dir: Path, region: str = ""
) -> list[dict[str, Any]]:
    """One row per built topic, best trend score first: the numbers to show a top list from.

    trend_score  0-100, how strongly the topic is trending: page-view growth, search interest, news, discussion and
                 regional fit, as weighted by the collector (see the signals of its trend event)
    interest     Google Trends interest over the last 7 days as an index: the topic with the most is 100. Every topic is
                 on the same scale (see scout/interest.py); empty when Google gave no answer for it
    """
    interest = {
        r["topic_id"]: r
        for r in read(live_dir / "trend_interest.csv")
        if not region or r.get("geo") == region
    }
    hottest = max(
        (float(r["interest_week"] or 0) for r in interest.values()), default=0.0
    )
    snapshots = read(live_dir / "trend_snapshots.csv")
    search = {
        r["topic_id"]: r
        for r in read(live_dir / "trend_search.csv")
        if not region or r.get("region") == region
    }
    rows: list[dict[str, Any]] = []
    for c in chosen:
        g = interest.get(c["_id"])
        sr = search.get(c["_id"], {})
        place, traffic = top_search_hit(snapshots, c["_names"])
        rows.append(
            {
                "topic": c["topic"],
                "language": c["_language"],
                "state": c["_region"],
                "trend_score": round(c["_score"], 1),
                "interest": round(100 * float(g["interest_week"]) / hottest, 1)
                if g and hottest > 0
                else "",
                "interest_direction": g["direction"] if g else "",
                "interest_source": "google_trends" if g else "none",
                "growth_pct": round(c["_growth"]),
                "recent_views": round(c["_views"]),
                "top_search": place,
                "top_search_traffic": traffic,
                "search_score": sr.get("search_score", ""),
                "search_basis": sr.get("basis", ""),
                "youtube_views": sr.get("youtube_views", ""),
            }
        )
    rows.sort(
        key=lambda r: (
            -float(r["search_score"] or 0),
            -r["trend_score"],
            -float(r["interest"] or 0),
            r["topic"],
        )
    )
    return [{"rank": i, **r} for i, r in enumerate(rows, start=1)]


def english_gate(
    tables: list[list[dict[str, Any]]], live_dir: Path, model: Model | None
) -> int:
    """The last check before a file is written: any cell with letters of another script is sent to the model for an English
    form; if it still has none, the cell is emptied. Returns how many cells were not English. The files are English only,
    whatever an earlier step let through."""
    cells = {
        v
        for rows in tables
        for r in rows
        for v in r.values()
        if isinstance(v, str) and v and not is_latin(v)
    }
    if not cells:
        return 0
    got = english_names(
        sorted(cells), live_dir / "english_names.json", model, any_language=True
    )
    for rows in tables:
        for r in rows:
            for k, v in r.items():
                if isinstance(v, str) and v and not is_latin(v):
                    r[k] = got.get(v, "") if is_latin(got.get(v, "x")) else ""
    return len(cells)


def latin_only(text: str) -> str:
    """The text without letters of any other script (a model's note may quote a name in Telugu)."""
    return " ".join(
        "".join(c for c in text if not c.isalpha() or is_latin(c))
        .replace("()", "")
        .split()
    )


def plain(text: str) -> str:
    """No commas or double quotes: DuckDB's CSV reader sniffs the quote character from the first rows."""
    return " ".join(text.replace(",", " ").replace('"', "'").split())


def top_searches(
    chosen: list[dict[str, Any]], live_dir: Path, english: dict[str, str]
) -> list[dict[str, Any]]:
    """What India is searching for now: Google's trending-now lists of the latest day, in English, with the topic each
    one is about when it is one of ours."""
    snapshots = read(live_dir / "trend_snapshots.csv")
    if not snapshots:
        return []
    day = max(s["snapshot_date"] for s in snapshots)
    rows = []
    for s in sorted(
        (x for x in snapshots if x["snapshot_date"] == day),
        key=lambda x: (x["list_region"], int(x["rank"] or 99)),
    ):
        text = f"{s['query']} {s['news_title']}".lower()
        topic = next(
            (
                c["topic"]
                for c in chosen
                if any(len(n) >= 4 and n.lower() in text for n in c["_names"])
            ),
            "",
        )
        rows.append(
            {
                "date": day,
                "region": s["list_region"],
                "rank": s["rank"],
                "search": plain(english.get(s["query"], s["query"])),
                "traffic": s["approx_traffic"],
                "headline": plain(english.get(s["news_title"], s["news_title"])),
                "our_topic": topic,
            }
        )
    return rows


def dummy_cast(
    titles: list[dict[str, str]],
    topic: str,
    language: str,
    genre: str,
    y0: int,
    y1: int,
) -> str:
    """A cast name from the archive for a topic that names no person: a title of the topic's language, genre and years
    (else of its language) that has one. The pick depends only on the topic's name, so every build gives the same one."""
    fit = [
        t
        for t in titles
        if t["language"] == language
        and t["genre"] == genre
        and y0 <= int(t["release_year"]) <= y1
    ]
    pool = fit or [t for t in titles if t["language"] == language] or titles
    names = sorted({n for t in pool for n in t["cast"].split("|") if n})
    if not names:
        return ""
    return names[sum(topic.encode()) % len(names)]


def trend_run_row(
    live_dir: Path, events: list[dict[str, str]], topics_built: int, events_built: int
) -> dict[str, Any]:
    """What the Archive pipeline's gate reads: when the trends were collected, checked and built, and how it went."""
    collected = max((e["detected_at"] for e in events), default="")
    try:
        saved = json.loads((live_dir / "check_report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    checked = saved.get("collected_at") == collected and bool(saved.get("checked_at"))
    passed = int(saved.get("passed", 0)) if checked else 0
    rejected = len(saved.get("rejected", [])) if checked else 0
    built_at = datetime.now().isoformat(timespec="seconds")
    status = (
        "not_checked"
        if not checked
        else "no_topics"
        if not topics_built or not passed
        else "success"
    )
    return {
        "run_id": "R" + "".join(c for c in built_at if c.isdigit()),
        "status": status,
        "collected_at": collected,
        "checked_at": saved.get("checked_at", "") if checked else "",
        "built_at": built_at,
        "events_found": len(events),
        "events_passed": passed,
        "events_rejected": rejected,
        "topics_built": topics_built,
        "events_built": events_built,
        "min_state_confidence": saved.get("min_state_confidence", "")
        if checked
        else "",
    }


def build(
    folder: Path,
    *,
    max_topics: int = 25,
    relevance: tuple[str, ...] = ("high", "medium"),
    check: bool = False,
    min_state_confidence: float = 0.7,
    model: Model | None = None,
    region: str = "",
) -> Report:
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    as_of = date.fromisoformat(meta["as_of_date"])
    weeks = canonical_weeks(as_of)
    report = Report()

    tmp = folder.with_name(folder.name + ".building")
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(
        folder, tmp, ignore=shutil.ignore_patterns("live", "README.md", "__pycache__")
    )
    (tmp / "output").mkdir(exist_ok=True)
    topics: list[dict[str, Any]] = []
    taken: set[str] = set()
    live_dir = folder / "live"
    if check and checked_ids(live_dir, read(live_dir / "trend_events.csv")) is None:
        from scout.trend_check import run_check

        # no check on these very trends yet: run the real check now, so the files are built only from what passes
        run_check(live_dir, min_state_confidence, save=True)
    chosen, history, events, wikidata = pick_topics(
        live_dir,
        weeks,
        taken,
        max_topics,
        report,
        relevance,
        checked_ids(live_dir, read(live_dir / "trend_events.csv")),
    )
    # the pipeline's files are English only: a topic or a person named in Tamil or Telugu script gets an English form
    english = english_names(
        [
            *(c["topic"] for c in chosen),
            *(c["cast_member"] for c in chosen),
            *(name for name, _ in report.skipped),
        ],
        live_dir / "english_names.json",
        model,
    )
    # Google's trending lists come in any language (Hindi, Telugu, Spanish ...): English for every search and headline
    snapshots = read(live_dir / "trend_snapshots.csv")
    english.update(
        english_names(
            [x for r in snapshots for x in (r["news_title"], r["query"])],
            live_dir / "english_names.json",
            model,
            any_language=True,
            context={r["query"]: r["news_title"] for r in snapshots},
        )
    )
    seen_english: set[str] = set()
    for c in chosen:
        c["topic"] = english.get(c["topic"], c["topic"])
        c["cast_member"] = english.get(c["cast_member"], c["cast_member"])
        while c["topic"].lower() in seen_english:  # two names can share an English form
            c["topic"] += " (2)"
        seen_english.add(c["topic"].lower())
    report.skipped = [(english.get(name, name), why) for name, why in report.skipped]
    territories = [r["territory_code"] for r in read(find(tmp, "territories.csv"))]
    archive_titles = (
        read(find(tmp, "titles_regional.csv"))
        if find(tmp, "titles_regional.csv").is_file()
        else []
    )
    for c in chosen:
        if not c["cast_member"] and archive_titles:
            c["cast_member"] = dummy_cast(
                archive_titles,
                c["topic"],
                c["_language"],
                c["genre"],
                c["year_from"],
                c["year_to"],
            )

    trends: list[dict[str, Any]] = []
    live_events = read(live_dir / "trend_events.csv")
    by_topic_event: dict[str, list[dict[str, str]]] = defaultdict(list)
    for e in live_events:
        by_topic_event[e["topic_id"]].append(e)

    new_events: list[dict[str, Any]] = []
    regions: list[dict[str, Any]] = []
    next_n = 1
    google_weeks: dict[str, dict[str, float]] = defaultdict(dict)
    for r in read(live_dir / "trend_interest_weekly.csv"):
        google_weeks[r["topic_id"]][r["week"]] = float(r["interest"])
    sources_used: dict[str, int] = defaultdict(int)
    for c in chosen:
        views = history[c["_id"]]
        series, origin = weekly_interest(weeks, views, google_weeks.get(c["_id"], {}))
        sources_used[origin] += 1
        for terr in territories:
            for i, w in enumerate(weeks):
                interest = series[i] if terr == "IN" else FLAT_INTEREST
                trends.append(
                    {
                        "topic": c["topic"],
                        "territory": terr,
                        "week": w,
                        "search_interest": interest,
                    }
                )
        topics.append({k: v for k, v in c.items() if not k.startswith("_")})
        regions.append(
            {
                "topic": c["topic"],
                "language": c["_language"],
                "region_code": c["_region"],
            }
        )
        report.added.append(c["topic"])
        for ev in by_topic_event[c["_id"]]:
            release = next(
                (
                    m.group(1)
                    for sid in json.loads(ev["evidence_source_ids"])
                    if (m := RELEASE.search(wikidata.get(sid, "")))
                ),
                "",
            )
            kind = ev.get("event_kind", "") or ("release" if release else "")
            if kind not in ("release", "award", "anniversary", "sports"):
                continue
            day = release if kind == "release" and release else ev["event_start"]
            text = " ".join(NAME_STRIP.sub(" ", ev["trend_reason"]).split())[:140]
            new_events.append(
                {
                    "event_id": f"E{next_n:03d}",
                    "date": day,
                    "territory": "IN",
                    "kind": kind,
                    "description": f"{c['topic']}: {text}"
                    if text
                    else f"{c['topic']}: {kind} in the news",
                    "related_topic": c["topic"],
                }
            )
            next_n += 1
    report.events_added = len(new_events)

    write(
        tmp / "output" / "topics.csv",
        ["topic", "genre", "year_from", "year_to", "cast_member"],
        topics,
    )
    write(
        tmp / "output" / "trends_weekly.csv",
        ["topic", "territory", "week", "search_interest"],
        trends,
    )
    # extension table: the language and state of each live topic. The state is IN, one state (IN-TG) or
    # two candidates (IN-TG|IN-AP) when the evidence cannot tell them apart.
    write(
        tmp / "output" / "topic_region.csv",
        ["topic", "language", "region_code"],
        regions,
    )
    top_table = top_trends(chosen, live_dir, region)
    # the themes and the records behind them come from the themes step (scout/themes.py); a run without it has none
    theme_rows = read(live_dir / "trend_themes.csv")
    record_rows = read(live_dir / "trends.csv")
    gated = english_gate([theme_rows, record_rows, top_table], live_dir, model)
    if gated:
        print(
            f"  build: {gated} cells were not in English letters; sent to the model, emptied when it had no English form"
        )
    write(
        tmp / "output" / "top_trends.csv",
        [
            "rank", "topic", "language", "state", "trend_score", "interest", "interest_direction",
            "interest_source", "growth_pct", "recent_views", "top_search", "top_search_traffic",
            "search_score", "search_basis", "youtube_views",
        ],
        top_table,
    )  # fmt: skip
    write(tmp / "output" / "trend_themes.csv", THEME_COLUMNS, theme_rows)
    write(tmp / "output" / "trends.csv", RECORD_COLUMNS, record_rows)
    write(
        tmp / "output" / "top_searches.csv",
        ["date", "region", "rank", "search", "traffic", "headline", "our_topic"],
        top_searches(chosen, live_dir, english),
    )
    write(
        tmp / "output" / "trend_run.csv",
        TREND_RUN_COLUMNS,
        [trend_run_row(live_dir, live_events, len(topics), len(new_events))],
    )
    write(
        tmp / "output" / "events.csv",
        ["event_id", "date", "territory", "kind", "description", "related_topic"],
        new_events,
    )
    if not topics:
        shutil.rmtree(tmp)
        raise BuildError(
            "no live topic could be converted: run make trends, then check the skipped reasons"
        )
    if not new_events:
        shutil.rmtree(tmp)
        raise BuildError(
            "no live event has a kind (release, award, anniversary or sports): the dataset needs events"
        )
    meta["live"] = {
        "signals": "live-only",
        "live_collected_at": max((e["detected_at"] for e in live_events), default=""),
        "topics": report.added,
        "note": (
            f"For these topics the IN trends_weekly rows are Google search interest where Google answered ({sources_used['google_trends']} topics; earlier weeks "
            f"are Wikipedia page views brought to the same level) and Wikipedia page views alone otherwise ({sources_used['wikipedia']} topics); any other "
            "territory in territories.csv is a flat synthetic series (the Indian archive has only IN)."
        ),
    }
    (tmp / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    (tmp / "output" / "build_report.json").write_text(
        json.dumps(
            {
                "added": report.added,
                "skipped": [{"topic": t, "why": w} for t, w in report.skipped],
                "events_added": report.events_added,
                "signals": "live-only",
                "not_english": sorted(
                    {
                        c["topic"]
                        for c in chosen
                        if not is_latin(c["topic"] + c["cast_member"])
                    }
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    problems = validate(tmp)
    if problems:
        shutil.rmtree(tmp)
        raise BuildError(
            "data/out would not pass the validator: " + "; ".join(problems[:5])
        )
    (folder / "output").mkdir(exist_ok=True)
    for name in WRITTEN:
        target = folder / name if name == "meta.json" else folder / "output" / name
        (tmp / name if name == "meta.json" else tmp / "output" / name).replace(target)
        if name != "meta.json" and (folder / name).is_file():
            (folder / name).unlink()  # a file left at the top level by the older layout
    shutil.rmtree(tmp)
    return report


def validate(folder: Path) -> list[str]:
    """The Media Studio's public-data validator, over the whole folder."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    # demo/ is not type-checked, so its validator is loaded as plain objects
    import importlib

    COLUMNS: dict[str, str] = importlib.import_module("demo.media_api.datasets").COLUMNS
    PublicValidation: Any = importlib.import_module(
        "demo.media_api.validation"
    ).PublicValidation

    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    v = PublicValidation(meta)
    problems: dict[str, int] = defaultdict(int)
    for name in COLUMNS:
        for row in read(find(folder, f"{name}.csv")):
            try:
                v.row(name, row)
            except (ValueError, KeyError, TypeError) as exc:
                problems[f"{name}: {str(exc)[:80]}"] += 1
    try:
        v.finish(constant_dir(folder))  # the contract documents are in constant/
    except (ValueError, KeyError, TypeError, OSError) as exc:
        problems[f"finish: {str(exc)[:100]}"] += 1
    return [f"{msg} (x{n})" for msg, n in problems.items()]


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--dir", type=Path, default=Path("data/out"))
    ap.add_argument("--max-topics", type=int, default=25, help="live topics added")
    ap.add_argument(
        "--check",
        action="store_true",
        help="run the evidence check first if these trends have not been checked",
    )
    ap.add_argument("--min-state-confidence", type=float, default=0.7)
    ap.add_argument(
        "--no-model",
        action="store_true",
        help="do not ask the model for English names (names already in the cache are still used)",
    )
    ap.add_argument(
        "--relevance",
        choices=["high", "medium"],
        default="medium",
        help="the lowest film relevance kept (medium keeps high and medium)",
    )
    ap.add_argument(
        "--region",
        default="",
        help="the region whose interest and search numbers rank the topics, e.g. IN-TN",
    )
    args = ap.parse_args()
    report = build(
        args.dir,
        max_topics=args.max_topics,
        relevance=("high",) if args.relevance == "high" else ("high", "medium"),
        check=args.check,
        min_state_confidence=args.min_state_confidence,
        model=None if args.no_model else make_model(),
        region=args.region,
    )
    print(f"built the trend files in {args.dir} from {args.dir / 'live'}")
    print(
        f"  live topics added: {len(report.added)}; events added: {report.events_added}"
    )
    for name in report.added:
        print(f"    + {name}")
    for name, why in report.skipped[:15]:
        print(f"    - skipped {name}: {why}")


if __name__ == "__main__":
    main()
