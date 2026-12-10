"""scout.build_out: data/in -> data/out, with a live topic added in the canonical format."""

import csv
import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from scout.build_out import BuildError, build, canonical_weeks

ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 12, 6)  # a Sunday


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("base") / "in"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "data" / "generate.py"),
            "--seed",
            "7",
            "--out",
            str(out),
            "--as-of",
            AS_OF.isoformat(),
        ],
        check=True,
        capture_output=True,
    )
    return out


def write(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def topic(tid: str, name: str, **over: object) -> dict[str, object]:
    return {
        "topic_id": tid, "canonical_name": name, "film_relevance": "high", "archive_genre": "drama",
        "archive_year_from": 1980, "archive_year_to": 1999, **over,
    }  # fmt: skip


def make_input(
    base: Path,
    tmp: Path,
    topics: list[dict[str, object]],
    weeks: list[str] | None = None,
    kind: str = "release",
) -> Path:
    src = tmp / "in"
    shutil.copytree(base, src)
    (src / "test_signals").mkdir()
    for name in ("topics.csv", "trends_weekly.csv", "events.csv"):
        shutil.move(str(src / name), str(src / "test_signals" / name))
    live = src / "live"
    live.mkdir()
    write(live / "trend_topics.csv", topics)
    write(
        live / "trend_events.csv",
        [
            {"event_id": f"E{i}", "topic_id": t["topic_id"], "trend_score": 90 - i, "category": "film", "event_start": "2026-12-01", "event_kind": kind,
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


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_the_weeks_are_the_52_mondays_ending_at_the_latest_monday() -> None:
    weeks = canonical_weeks(AS_OF)
    assert len(weeks) == 52 and weeks[-1] == "2026-11-30" and weeks[0] == "2025-12-08"


def test_a_live_topic_is_built_in_the_canonical_format_and_the_result_validates(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    report = build(src, tmp_path / "out")
    out = tmp_path / "out"
    assert report.added == ["Makkal Kaavalan"]
    t = rows(out / "topics.csv")
    assert t == [
        {
            "topic": "Makkal Kaavalan",
            "genre": "drama",
            "year_from": "1980",
            "year_to": "1999",
            "cast_member": "",
        }
    ]
    mine = rows(out / "trends_weekly.csv")
    assert len(mine) == 15 * 52 and {r["topic"] for r in mine} == {"Makkal Kaavalan"}
    india = {
        r["week"]: int(r["search_interest"]) for r in mine if r["territory"] == "IN"
    }
    assert (
        india["2026-11-30"] == 100 and india["2026-11-23"] == 20
    )  # 50 views at the peak, 10 before: 20% of it
    assert {r["search_interest"] for r in mine if r["territory"] == "FR"} == {
        "20"
    }  # the synthetic flat series
    ev = rows(out / "events.csv")
    assert [(e["kind"], e["territory"], e["related_topic"]) for e in ev] == [
        ("release", "IN", "Makkal Kaavalan")
    ]
    assert "," not in ev[0]["description"] and ev[0]["event_id"] == "E001"
    meta = json.loads((out / "meta.json").read_text())
    assert meta["live"]["signals"] == "live-only" and meta["live"]["topics"] == [
        "Makkal Kaavalan"
    ]


def test_with_test_signals_the_generated_trend_files_are_kept_and_live_rows_added(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    generated = len(rows(src / "test_signals" / "topics.csv"))
    build(src, tmp_path / "out", with_test_signals=True)
    out = tmp_path / "out"
    assert len(rows(out / "topics.csv")) == generated + 1
    assert rows(out / "events.csv")[-1]["related_topic"] == "Makkal Kaavalan"
    assert json.loads((out / "meta.json").read_text())["live"]["signals"] == "live+test"


def test_everything_else_is_copied_unchanged(base: Path, tmp_path: Path) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    build(src, tmp_path / "out")
    for name in (
        "titles.csv",
        "contracts.csv",
        "rights_queue.csv",
        "viewing_monthly.csv",
        "ad_demand_weekly.csv",
        "costs.csv",
    ):
        assert (src / name).read_bytes() == (tmp_path / "out" / name).read_bytes()
    assert (tmp_path / "out" / "_key").is_dir() and not (
        tmp_path / "out" / "live"
    ).exists()


def test_topics_that_cannot_be_converted_are_skipped_with_a_reason(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(
        base,
        tmp_path,
        [
            topic("T1", "Good One"),
            topic("T2", "Low One", film_relevance="low"),
            topic("T3", "No Genre", archive_genre=""),
            topic("T4", "Bad Years", archive_year_from=1990, archive_year_to=1980),
            topic("T5", "Has, Comma"),
        ],
    )
    report = build(src, tmp_path / "out")
    assert report.added == [
        "Good One",
        "Has Comma",
    ]  # the comma would break DuckDB's CSV detection
    reasons = dict(report.skipped)
    assert (
        "film relevance" in reasons["Low One"]
        and "genre" in reasons["No Genre"]
        and "years" in reasons["Bad Years"]
    )


def test_a_history_for_other_weeks_leaves_no_topic_and_the_old_output_is_kept(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(
        base, tmp_path, [topic("T1", "Makkal Kaavalan")], weeks=["2026-01-05"]
    )
    out = tmp_path / "out"
    out.mkdir()
    (out / "marker").write_text("old")
    with pytest.raises(BuildError, match="no live topic"):
        build(src, out)
    assert (out / "marker").read_text() == "old"  # nothing was replaced


def test_a_live_set_without_any_event_kind_is_refused(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")], kind="")
    with pytest.raises(BuildError, match="no live event has a kind"):
        build(src, tmp_path / "out")


def test_the_same_input_gives_the_same_output(base: Path, tmp_path: Path) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    build(src, tmp_path / "a")
    build(src, tmp_path / "b")
    for name in ("topics.csv", "trends_weekly.csv", "events.csv", "meta.json"):
        assert (tmp_path / "a" / name).read_bytes() == (
            tmp_path / "b" / name
        ).read_bytes()


def test_a_broken_result_is_refused(base: Path, tmp_path: Path) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    (src / "territories.csv").write_text(
        "territory_code,region\nIN,South Asia\n", encoding="utf-8"
    )  # 15 are required
    with pytest.raises(BuildError, match="validator"):
        build(src, tmp_path / "out")
    assert not (tmp_path / "out").exists()
