"""scout.themes: the themes a region searches and watches, counted from real records; and the 52-week interest from Google."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from contract.model import FakeModel
from scout.build_out import weekly_interest
from scout.interest import Item, collect
from scout.theme_match import match_theme
from scout.themes import (
    REGIONS,
    Avoid,
    Record,
    aggregate,
    apply_avoid,
    check,
    classify,
    clean_theme,
    fill,
    has_phrase,
    load_avoid,
    merge_names,
    name_in,
    records_of,
    run,
)


def _write(folder: Path, name: str, rows: list[dict[str, str]]) -> None:
    with (folder / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _live(folder: Path) -> None:
    _write(
        folder,
        "trend_topics.csv",
        [{"topic_id": "T1", "canonical_name": "Makkal Kaavalan", "topic_name": "x"}],
    )
    _write(folder, "trend_events.csv", [{"event_id": "E1", "topic_id": "T1", "region_code": "IN-TN", "language_code": "ta", "trend_reason": "a row", "evidence_source_ids": json.dumps(["S1"])}])  # fmt: skip
    _write(folder, "trend_sources.csv", [{"source_id": "S1", "article_title": "Police officer film row", "published_at": "2026-12-09T10:00", "raw_data": json.dumps({"summary": "A cop story."})}])  # fmt: skip
    _write(
        folder,
        "trend_interest.csv",
        [
            {
                "topic_id": "T1",
                "geo": "IN-TN",
                "interest_week": "40",
                "fetched_at": "2026-12-10T10:00:00",
            }
        ],
    )
    _write(folder, "trend_videos.csv", [{"region": "IN-TN", "topic_id": "T1", "video_id": "v1", "title": "Makkal Kaavalan trailer", "views": "6665023", "date": "2026-11-30T10:00:00Z"}])  # fmt: skip
    _write(folder, "trend_snapshots.csv", [{"snapshot_id": "N1", "snapshot_date": "2026-12-10", "list_region": "IN-TN", "rank": "1", "query": "tiger", "approx_traffic": "20K+", "news_title": "Tiger spotted near village"}])  # fmt: skip


def test_records_are_every_real_item_of_the_region_with_its_own_numbers(
    tmp_path: Path,
) -> None:
    _live(tmp_path)
    got = {r.source: r for r in records_of(tmp_path, "IN-TN")}
    assert set(got) == {"news", "search", "youtube", "trending list"}
    assert (
        got["youtube"].views == 6_665_023
        and got["trending list"].searches == 20_000
        and got["search"].interest == 40
    )


def test_a_theme_is_a_short_lower_case_keyword_and_a_name_must_be_in_the_text() -> None:
    assert (
        clean_theme("Temple  Festival!!") == "temple festival"
        and clean_theme("A B C D E") == "a b c"
    )
    assert name_in("K Manikandan", "K Manikandan stars in the film") is True
    assert name_in("Vijay Sethupathi", "K Manikandan stars in the film") is False
    assert name_in("Anyone", "மக்கள் காவலன்") is None


def test_the_classifier_tags_records_and_the_checker_agent_drops_what_the_text_does_not_say(
    tmp_path: Path,
) -> None:
    _live(tmp_path)
    records = [
        r for r in records_of(tmp_path, "IN-TN") if r.source in ("news", "youtube")
    ]
    ids = {r.source: r.record for r in records}
    tags = {"tags": [
        {"record": ids["news"], "themes": ["Police", "romance"], "title_en": "Police officer film row", "movie": "Makkal Kaavalan", "names": ["Vijay Sethupathi"]},
        {"record": ids["youtube"], "themes": ["police"], "title_en": "Makkal Kaavalan trailer", "names": []},
    ]}  # fmt: skip
    verdicts = {
        "verdicts": [
            {"record": ids["news"], "themes_ok": ["police"], "names_ok": False},
            {"record": ids["youtube"], "themes_ok": ["police"]},
        ]
    }
    model = FakeModel(
        [
            json.dumps(tags),
            json.dumps({"thought": "done", "tool": "final_answer", "args": verdicts}),
        ]
    )
    assert classify(records, model) == ""
    apply_avoid(records, Avoid(themes=[], records=[]))
    assert check(records, model) == ""
    news = next(r for r in records if r.source == "news")
    assert news.themes == ["police"] and news.names == [] and news.check == "corrected"


def test_themes_add_up_views_and_searches_and_the_best_theme_scores_100_on_each_part() -> (
    None
):
    def rec(i: str, source: str, theme: str, **kw: Any) -> Record:
        return Record(
            record=i,
            region="IN-TN",
            source=source,
            title=i,
            text=i,
            themes=[theme],
            check="verified",
            **kw,
        )

    rows = aggregate([rec("a", "youtube", "police", views=1_000_000), rec("b", "news", "police"), rec("c", "youtube", "tiger", views=1_000), rec("d", "search", "tiger", interest=5.0)], "IN-TN")  # fmt: skip
    assert (
        [r["theme"] for r in rows] == ["police", "tiger"]
        and rows[0]["views"] == 1_000_000
        and rows[0]["articles"] == 1
    )
    assert rows[0]["score"] > rows[1]["score"] > 0


def test_dummy_themes_fill_up_to_ten_and_score_below_every_real_one() -> None:
    rows: list[dict[str, Any]] = [
        {"theme": "police", "score": 90.0},
        {"theme": "tiger", "score": 60.0},
    ]
    assert fill(rows, "IN-TN", 10) == 8 and len(rows) == 10
    dummy = [r for r in rows if r.get("origin") == "dummy"]
    assert all(
        r["score"] < 60 and r["checked"] == "dummy" and r["records"] == 0 for r in dummy
    )
    assert fill(rows, "IN-TN", 10) == 0  # nothing more is added once there are ten


def test_a_run_without_a_model_still_writes_the_files_with_dummy_themes_marked(
    tmp_path: Path,
) -> None:
    _live(tmp_path)
    summary = run(tmp_path, ["IN-TN"], None, fill_to=10)
    assert summary["themes"] == 10 and summary["dummy"] == 10  # no model: no real theme
    themes = list(
        csv.DictReader((tmp_path / "trend_themes.csv").open(encoding="utf-8"))
    )
    assert (
        {t["origin"] for t in themes} == {"dummy"}
        and themes[0]["rank"] == "1"
        and REGIONS["Tamil Nadu"] == "IN-TN"
    )
    assert (tmp_path / "trends.csv").is_file()


def test_old_titles_match_on_story_words_and_genre_and_episodes_make_one_show() -> None:
    theme = {
        "rank": "1",
        "theme": "police",
        "actors": "",
        "archive_genres": "crime; action",
        "story_words": "police; inspector",
    }
    base = {
        "language": "ta",
        "release_year": "2000",
        "cast": "Somebody",
        "series_id": "",
    }
    titles = [
        {**base, "title_id": "T1", "kind": "film", "title": "Night Beat", "genre": "crime", "synopsis": "A police inspector at night."},
        {**base, "title_id": "T2", "kind": "film", "title": "Garden", "genre": "family", "synopsis": "Sisters plant a garden."},
        {**base, "title_id": "T4", "kind": "episode", "series_id": "S1", "title": "Beat Cop Ep 1", "genre": "crime", "synopsis": "A police constable."},
        {**base, "title_id": "T5", "kind": "episode", "series_id": "S1", "title": "Beat Cop Ep 2", "genre": "crime", "synopsis": "The police inspector."},
    ]  # fmt: skip
    got = {m["key"]: m for m in match_theme(theme, titles)}
    assert (
        set(got) == {"T1", "S1"}
        and got["S1"]["episodes"] == 2
        and got["S1"]["title"] == "Beat Cop"
    )


def test_weekly_interest_uses_google_where_it_has_weeks_and_brings_older_weeks_to_its_level() -> (
    None
):
    weeks = [f"2026-{m:02d}-01" for m in range(1, 13)]
    views = {w: 100.0 for w in weeks}
    google = {w: 40.0 for w in weeks[4:]}
    series, source = weekly_interest(weeks, views, google)
    assert source == "google_trends" and series == [100] * 12
    assert weekly_interest(weeks, views, {weeks[0]: 5.0})[1] == "wikipedia"


def test_collect_gives_the_weekly_curve_on_the_shared_scale() -> None:
    points = [{"date": f"2026-12-{d:02d}", "values": {"a": 50.0}} for d in range(1, 15)]
    summary = {
        "a": {
            "available": True,
            "mean": 50.0,
            "latest": 50.0,
            "peak": 50.0,
            "peak_date": "2026-12-14",
            "direction": "steady",
        }
    }
    weekly: list[dict[str, Any]] = []
    collect(
        lambda tool, args: json.dumps({"points": points, "summary": summary}),
        [Item("T1", "a", 10.0)],
        weekly=weekly,
    )
    assert weekly and all(w["interest"] == 100.0 for w in weekly)


def test_the_avoid_list_matches_whole_words_in_any_case() -> None:
    assert has_phrase("Heavy RAIN in the city", "rain") and not has_phrase(
        "the train is late", "rain"
    )
    assert has_phrase("record box office day", "box office") and not has_phrase("", "x")


def _rec(i: str, text: str, themes: list[str]) -> Record:
    return Record(
        record=i,
        region="IN-TN",
        source="news",
        title=text,
        text=text,
        raw_themes=themes,
    )


def test_an_avoided_theme_word_is_dropped_and_an_avoided_phrase_removes_the_whole_record() -> (
    None
):
    records = [
        _rec("a", "Police chase", ["police", "box office"]),
        _rec("b", "Box office day one", ["police"]),
        _rec("c", "Heavy rain", ["rain"]),
    ]
    counted = apply_avoid(records, Avoid(themes=["box office"], records=["day one"]))
    assert (
        records[0].themes == ["police"]
        and records[1].themes == []
        and records[1].check == "avoided: day one"
    )
    assert records[2].themes == ["rain"]
    assert counted == {"records": {"day one": 1}, "themes": {"box office": 1}}


def test_the_avoid_file_is_read_as_json_and_a_missing_file_gives_the_media_words(
    tmp_path: Path,
) -> None:
    f = tmp_path / "avoid.json"
    f.write_text(
        json.dumps({"avoid_themes": ["Reaction"], "avoid_records": ["Box Office "]}),
        encoding="utf-8",
    )
    got = load_avoid(f)
    assert got.themes == ["reaction"] and got.records == ["box office"]
    assert "trailer" in load_avoid(tmp_path / "none.json").themes


def test_a_short_name_joins_the_fullest_form_of_the_same_name() -> None:
    assert merge_names(["Manikandan", "K Manikandan", "K. Manikandan Rao", "Arya"]) == [
        "K. Manikandan Rao",
        "Arya",
    ]
