"""Build data/out from data/in.

    make build-out                       # data/in -> data/out
    uv run python -m scout.build_out --in data/in --out data/out --max-topics 25

data/in is the input; data/out is rebuilt from it and is never edited by hand. The build:

1. copies the frozen base (archive tables, contracts, meta.json, the answer key) unchanged;
2. builds the three trend files the pipeline reads (topics, trends_weekly, events) from the live trends in
   data/in/live, in the same format as the generated ones. By default they hold live topics only. With
   --with-test-signals the generated ones in data/in/test_signals are included too (for scoring runs):
   - topics.csv         a live topic becomes a row: topic, genre, year_from, year_to, no cast_member
                        (the archive's cast names are invented, so a real actor cannot match by cast);
   - trends_weekly.csv  52 weeks, 15 territories per live topic: IN is the real weekly page-view interest
                        (scaled 0-100); the other 14 territories are a flat synthetic series;
   - events.csv         only events whose kind is known: a Wikidata release date becomes `release`, a sports
                        trend becomes `sports`;
3. checks the result with the Media Studio's validator, and only then replaces data/out.

The same input always gives the same output: nothing here is random or reads the network.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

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


def pick_topics(
    live_dir: Path, weeks: list[str], taken: set[str], max_topics: int, report: Report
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
        if t["film_relevance"] not in ("high", "medium"):
            why = "film relevance is not high or medium"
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
                "cast_member": "",
                "_id": e["topic_id"],
                "_language": e.get("language_code", ""),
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


def build(
    src: Path, out: Path, *, max_topics: int = 25, with_test_signals: bool = False
) -> Report:
    meta = json.loads((src / "meta.json").read_text(encoding="utf-8"))
    as_of = date.fromisoformat(meta["as_of_date"])
    weeks = canonical_weeks(as_of)
    report = Report()

    tmp = out.with_name(out.name + ".building")
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(
        src,
        tmp,
        ignore=shutil.ignore_patterns(
            "live", "test_signals", "README.md", "__pycache__"
        ),
    )
    # the generated trend files: only for scoring runs
    base = src / "test_signals" if with_test_signals else None

    topics: list[dict[str, Any]] = list(read(base / "topics.csv")) if base else []
    taken = {t["topic"].lower() for t in topics}
    chosen, history, events, wikidata = pick_topics(
        src / "live", weeks, taken, max_topics, report
    )
    territories = [r["territory_code"] for r in read(tmp / "territories.csv")]

    trends: list[dict[str, Any]] = (
        list(read(base / "trends_weekly.csv")) if base else []
    )
    base_events = read(base / "events.csv") if base else []
    live_events = read(src / "live" / "trend_events.csv")
    by_topic_event: dict[str, list[dict[str, str]]] = defaultdict(list)
    for e in live_events:
        by_topic_event[e["topic_id"]].append(e)

    new_events: list[dict[str, Any]] = []
    regions: list[dict[str, Any]] = []
    next_n = max((int(e["event_id"][1:]) for e in base_events), default=0) + 1
    for c in chosen:
        views = history[c["_id"]]
        top = max(views.values())
        for terr in territories:
            for w in weeks:
                interest = (
                    round(100 * views[w] / top) if terr == "IN" else FLAT_INTEREST
                )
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
        tmp / "topics.csv",
        ["topic", "genre", "year_from", "year_to", "cast_member"],
        topics,
    )
    write(
        tmp / "trends_weekly.csv",
        ["topic", "territory", "week", "search_interest"],
        trends,
    )
    # extension table: the language and state of each live topic. The state is IN, one state (IN-TG) or
    # two candidates (IN-TG|IN-AP) when the evidence cannot tell them apart.
    write(tmp / "topic_region.csv", ["topic", "language", "region_code"], regions)
    write(
        tmp / "events.csv",
        ["event_id", "date", "territory", "kind", "description", "related_topic"],
        read(tmp / "events.csv") + new_events,
    )
    if not topics:
        shutil.rmtree(tmp)
        raise BuildError(
            "no live topic could be converted: run make trends, then check the skipped reasons"
        )
    if not base_events and not new_events:
        shutil.rmtree(tmp)
        raise BuildError(
            "no live event has a kind (release, award, anniversary or sports): the dataset needs events"
        )
    meta["live"] = {
        "signals": "live+test" if with_test_signals else "live-only",
        "live_collected_at": max((e["detected_at"] for e in live_events), default=""),
        "topics": report.added,
        "note": "For these topics the IN trends_weekly rows are real Wikipedia page-view interest; the other 14 territories are a flat synthetic series.",
    }
    (tmp / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    (tmp / "build_report.json").write_text(
        json.dumps(
            {
                "added": report.added,
                "skipped": [{"topic": t, "why": w} for t, w in report.skipped],
                "events_added": report.events_added,
                "signals": "live+test" if with_test_signals else "live-only",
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
    if out.exists():
        shutil.rmtree(out)
    tmp.rename(out)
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
        for row in read(folder / f"{name}.csv"):
            try:
                v.row(name, row)
            except (ValueError, KeyError, TypeError) as exc:
                problems[f"{name}: {str(exc)[:80]}"] += 1
    try:
        v.finish(folder)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        problems[f"finish: {str(exc)[:100]}"] += 1
    return [f"{msg} (x{n})" for msg, n in problems.items()]


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--in", dest="src", type=Path, default=Path("data/in"))
    ap.add_argument("--out", type=Path, default=Path("data/out"))
    ap.add_argument(
        "--max-topics",
        type=int,
        default=25,
        help="live topics added",
    )
    ap.add_argument(
        "--with-test-signals",
        action="store_true",
        help="also include the generated topics, trends and events (for scoring runs)",
    )
    args = ap.parse_args()
    report = build(
        args.src,
        args.out,
        max_topics=args.max_topics,
        with_test_signals=args.with_test_signals,
    )
    print(f"built {args.out} from {args.src}")
    print(
        f"  live topics added: {len(report.added)}; events added: {report.events_added}"
    )
    for name in report.added:
        print(f"    + {name}")
    for name, why in report.skipped[:15]:
        print(f"    - skipped {name}: {why}")


if __name__ == "__main__":
    main()
