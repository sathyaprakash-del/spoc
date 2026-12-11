"""Shared test data: a small Indian archive, and live trend inputs to build the trend files from."""

from __future__ import annotations

import csv
import importlib.util
import shutil
import sys
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any

from scout.build_out import canonical_weeks

ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 12, 6)  # a Sunday


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "data" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def indian_archive(
    out: Path, seed: int = 7, films: int = 500, dramas: int = 40
) -> Path:
    """The regional lists and the canonical archive built from them, in `out` (no trend files yet)."""
    regional, canon = _load("regional"), _load("regional_canon")
    lists = out / "regional"
    regional.generate(seed, lists, AS_OF, films=films, dramas=dramas)
    canon.build(lists, out, seed, as_of=AS_OF)
    # the trend files the Trends finder writes: empty until a build puts live topics in them
    (out / "output").mkdir(exist_ok=True)
    for name, header in {
        "topics.csv": "topic,genre,year_from,year_to,cast_member",
        "trends_weekly.csv": "topic,territory,week,search_interest",
        "events.csv": "event_id,date,territory,kind,description,related_topic",
    }.items():
        (out / "output" / name).write_text(header + "\n", encoding="utf-8")
    return out


def write(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def topic(tid: str, name: str, **over: object) -> dict[str, object]:
    return {
        "topic_id": tid, "canonical_name": name, "film_relevance": "high", "archive_genre": "drama",
        "archive_year_from": 1980, "archive_year_to": 1999, **over,
    }  # fmt: skip


def make_input(
    base: Path,
    tmp: Path,
    topics: list[dict[str, Any]],
    weeks: list[str] | None = None,
    kind: str = "release",
) -> Path:
    """A copy of the archive with live trends in out/live, ready for scout.build_out."""
    src = tmp / "out"
    shutil.copytree(base, src)
    live = src / "live"
    live.mkdir()
    write(live / "trend_topics.csv", topics)
    write(
        live / "trend_events.csv",
        [
            {"event_id": f"E{i}", "topic_id": t["topic_id"], "trend_score": 90 - i, "category": "film", "event_start": "2026-12-01", "event_kind": kind, "language_code": "ta", "region_code": "IN-TN",
             "trend_reason": "Teaser, out now", "detected_at": "2026-12-09T10:00:00", "evidence_source_ids": "[]"}
            for i, t in enumerate(topics)
        ],
    )  # fmt: skip
    write(
        live / "trend_sources.csv",
        [
            {
                "source_id": "S1",
                "source_type": "wikipedia_pageviews",
                "article_title": "x",
            }
        ],
    )
    weeks = weeks or canonical_weeks(AS_OF)
    write(
        live / "trend_weekly_history.csv",
        [
            {"topic_id": t["topic_id"], "language_code": "ta", "week": w, "views": 10 + (40 if i == len(weeks) - 1 else 0), "interest": 0}
            for t in topics
            for i, w in enumerate(weeks)
        ],
    )  # fmt: skip
    return src
