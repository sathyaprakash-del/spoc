"""scout.build_out: data/in -> data/out, with a live topic added in the canonical format."""

import json
from pathlib import Path
from typing import Any

import pytest

from contract.layout import find
from scout.build_out import BuildError, build, canonical_weeks
from tests.helpers import AS_OF, make_input, rows, topic


def test_the_weeks_are_the_52_mondays_ending_at_the_latest_monday() -> None:
    weeks = canonical_weeks(AS_OF)
    assert len(weeks) == 52 and weeks[-1] == "2026-11-30" and weeks[0] == "2025-12-08"


def test_a_live_topic_is_built_in_the_canonical_format_and_the_result_validates(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    report = build(src)
    out = src
    assert report.added == ["Makkal Kaavalan"]
    t = rows(out / "output" / "topics.csv")
    cast = {
        n for r in rows(out / "constant" / "titles.csv") for n in r["cast"].split("|")
    }
    assert [{k: v for k, v in r.items() if k != "cast_member"} for r in t] == [
        {
            "topic": "Makkal Kaavalan",
            "genre": "drama",
            "year_from": "1980",
            "year_to": "1999",
        }
    ]
    assert (
        t[0]["cast_member"] in cast
    )  # a topic that names no person gets a cast name from the archive
    mine = rows(out / "output" / "trends_weekly.csv")
    assert len(mine) == 52 and {r["topic"] for r in mine} == {
        "Makkal Kaavalan"
    }  # India is the only territory
    india = {
        r["week"]: int(r["search_interest"]) for r in mine if r["territory"] == "IN"
    }
    assert (
        india["2026-11-30"] == 100 and india["2026-11-23"] == 20
    )  # 50 views at the peak, 10 before: 20% of it
    assert {r["territory"] for r in mine} == {"IN"}
    ev = rows(out / "output" / "events.csv")
    assert [(e["kind"], e["territory"], e["related_topic"]) for e in ev] == [
        ("release", "IN", "Makkal Kaavalan")
    ]
    assert "," not in ev[0]["description"] and ev[0]["event_id"] == "E001"
    meta = json.loads((out / "meta.json").read_text())
    assert meta["live"]["signals"] == "live-only" and meta["live"]["topics"] == [
        "Makkal Kaavalan"
    ]


def test_everything_else_is_copied_unchanged(base: Path, tmp_path: Path) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    before = {
        n: (src / "constant" / n).read_bytes()
        for n in (
            "titles.csv",
            "contracts.csv",
            "rights_queue.csv",
            "viewing_monthly.csv",
            "ad_demand_weekly.csv",
            "costs.csv",
        )
    }
    build(src)
    for name, data in before.items():
        assert (src / "constant" / name).read_bytes() == data
    assert (src / "constant" / "_key").is_dir() and (
        src / "live" / "trend_topics.csv"
    ).is_file()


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
    report = build(src)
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
    old = (src / "output" / "topics.csv").read_bytes()
    with pytest.raises(BuildError, match="no live topic"):
        build(src)
    assert (src / "output" / "topics.csv").read_bytes() == old  # nothing was replaced


def test_a_live_set_without_any_event_kind_is_refused(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")], kind="")
    with pytest.raises(BuildError, match="no live event has a kind"):
        build(src)


def test_the_same_input_gives_the_same_output_and_a_rebuild_changes_nothing(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    names = ("topics.csv", "trends_weekly.csv", "events.csv", "meta.json")
    build(src)
    first = {n: find(src, n).read_bytes() for n in names}
    build(src)
    assert {n: find(src, n).read_bytes() for n in names} == first
    assert (
        len(rows(src / "output" / "events.csv")) == 1
    )  # events are replaced, not appended


def test_a_broken_result_is_refused_and_the_files_stay(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    (src / "constant" / "territories.csv").write_text(
        "territory_code,region\nIN,South Asia\nFR,Europe\n", encoding="utf-8"
    )  # the ad demand has no rows for FR: the weekly grids are incomplete
    old = (src / "output" / "topics.csv").read_bytes()
    with pytest.raises(BuildError, match="validator"):
        build(src)
    assert (src / "output" / "topics.csv").read_bytes() == old
    assert not (tmp_path / "out.building").exists()


def test_the_trend_run_record_says_whether_the_trends_were_checked(
    base: Path, tmp_path: Path
) -> None:
    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    build(src)
    first = rows(src / "output" / "trend_run.csv")[0]
    assert (
        first["status"] == "not_checked"
        and first["topics_built"] == "1"
        and first["events_built"] == "1"
    )
    # a check on these very events, saved by the Trends finder, makes it a success
    collected = max(r["detected_at"] for r in rows(src / "live" / "trend_events.csv"))
    (src / "live" / "check_report.json").write_text(
        json.dumps(
            {
                "collected_at": collected,
                "checked_at": "2026-12-10T10:00:00",
                "passed": 1,
                "passed_event_ids": ["E0"],
                "rejected": [],
            }
        ),
        encoding="utf-8",
    )
    build(src)
    second = rows(src / "output" / "trend_run.csv")[0]
    assert (
        second["status"] == "success"
        and second["events_passed"] == "1"
        and second["checked_at"] == "2026-12-10T10:00:00"
    )
    # a check made on other trends does not count
    (src / "live" / "check_report.json").write_text(
        json.dumps(
            {
                "collected_at": "1999-01-01T00:00:00",
                "checked_at": "x",
                "passed": 9,
                "passed_event_ids": [],
            }
        ),
        encoding="utf-8",
    )
    build(src)
    assert rows(src / "output" / "trend_run.csv")[0]["status"] == "not_checked"


def test_the_studio_snapshot_carries_the_trend_record_and_the_regional_files(
    base: Path, tmp_path: Path
) -> None:
    import importlib

    datasets: Any = importlib.import_module(
        "demo.media_api.datasets"
    )  # demo/ is not type-checked
    fingerprint, public_files = datasets.fingerprint, datasets.public_files

    src = make_input(base, tmp_path, [topic("T1", "Makkal Kaavalan")])
    before = fingerprint(src)
    build(src)
    names = {f.name for f in public_files(src)}
    assert {"trend_run.csv", "topic_region.csv"} <= names
    assert not any("live" in f.parts or "_key" in f.parts for f in public_files(src))
    assert fingerprint(src) != before  # a new trend run is a new dataset for the Studio
