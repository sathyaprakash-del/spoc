"""schedule_pool: one theme for each title, the 20% rule for the planned themes, and the rescue from history.csv."""

from pathlib import Path

from fastlib.schedule_pool import build_pool, choose_plan, rescue  # noqa: E402

RULE = {"name": "15/10", "segment_minutes": 15, "break_minutes": 10}


def _row(
    tid: str,
    theme: str,
    rank: int,
    score: int,
    kind: str = "film",
    series: str = "",
    status: str = "cleared",
    best: str = "no",
    minutes: int = 100,
) -> dict[str, str]:
    return {
        "title_id": tid, "title": f"Title {tid}", "kind": kind, "series_id": series, "year": "2000", "genre": "drama", "duration_min": str(minutes),
        "theme": theme, "theme_rank": str(rank), "score": str(score), "best_theme": best, "status": status, "rights_holder": "H", "window": "w",
    }  # fmt: skip


STAGE2 = [
    {"theme": t, "rank": str(r), "final": "keep"}
    for t, r in (("a", 1), ("b", 2), ("c", 3), ("d", 4), ("e", 5))
]


def test_a_film_has_its_best_theme_only_and_a_series_keeps_one_theme() -> None:
    stage5 = [
        _row("F1", "a", 1, 5, best="yes"), _row("F1", "b", 2, 4), _row("F1", "c", 3, 3),  # fits three themes, best is a
        _row("E1", "b", 2, 6, "episode", "S1", best="yes"), _row("E1", "a", 1, 3, "episode", "S1"),
        _row("E2", "b", 2, 5, "episode", "S1", best="yes"),
        _row("E3", "a", 1, 4, "episode", "S1", best="yes"),  # one episode scores best in another theme
        _row("F2", "a", 1, 5, status="not_cleared", best="yes"),  # not usable
    ]  # fmt: skip
    rows, _ = build_pool(stage5, {"E1": "1", "E2": "2", "E3": "3"}, STAGE2, RULE)
    pool = {r["title_id"]: r for r in rows}
    assert set(pool) == {"F1", "E1", "E2", "E3"}
    assert (
        pool["F1"]["theme"] == "a"
        and pool["F1"]["other_themes_dropped"] == "2"
        and pool["F1"]["theme_score"] == "5"
    )
    assert {pool[e]["theme"] for e in ("E1", "E2", "E3")} == {
        "b"
    }  # two of three episodes vote b, so the series is b
    assert (
        pool["E3"]["theme_score"] == "" and pool["E3"]["episode_no"] == "3"
    )  # E3 has no score under b
    assert pool["F1"]["slot_minutes"] == "112"  # 100 minutes and 2 started hours of ads
    assert (
        pool["F1"]["on_air_minutes"] == "160" and pool["E1"]["on_air_minutes"] == "112"
    )  # a film has 6 breaks of 10 minutes; an episode keeps its slot


def test_a_theme_must_fill_a_fifth_of_the_week_or_the_next_one_is_tried() -> None:
    hours = {
        "a": 40.0,
        "b": 10.0,
        "c": 34.0,
        "d": 70.0,
        "e": 50.0,
    }  # of 168 hours: 24%, 6%, 20%, 42%, 30%
    plan = choose_plan(STAGE2, hours, n=3)
    assert [a["theme"] for a in plan["accepted"]] == [
        "a",
        "c",
        "d",
    ]  # b is skipped; c has 34 h, just above 20% (33.6 h)
    assert [s["theme"] for s in plan["skipped"]] == [
        "b"
    ] and "below the 20% needed" in plan["skipped"][0]["reason"]
    assert plan["open_slot_percent"] == 0.0
    short = choose_plan(STAGE2, {"a": 40.0, "b": 10.0}, n=3)
    assert [a["theme"] for a in short["accepted"]] == ["a"] and short[
        "open_slot_percent"
    ] == 40.0  # two missing themes leave an open slot
    dropped = [{"theme": "a", "rank": "1", "final": "drop"}, *STAGE2[1:]]
    assert (
        choose_plan(dropped, {"a": 90.0, "b": 50.0}, n=1)["accepted"][0]["theme"] == "b"
    )  # a was dropped


def test_removed_themes_are_tried_on_titles_nobody_holds_and_what_is_missing_is_an_open_slot() -> (
    None
):
    def title(tid: str, minutes: int) -> dict[str, str]:
        return {"title_id": tid, "kind": "film", "series_id": "", "episode_no": "", "year": "2000", "genre": "drama", "duration_min": str(minutes), "cast": "A B", "director": "", "synopsis": "an election and a rally"}  # fmt: skip

    titles = [
        title(f"T{i}", 100) for i in range(30)
    ]  # 30 films of 100 minutes: 160 minutes on air each with 15/10
    usable = {
        t["title_id"]: {"title": t["title_id"], "rights_holder": "H", "window": "w"}
        for t in titles
    }
    pool = [
        {"title_id": "T0", "in_plan": "yes"}
    ]  # T0 is already held by a planned theme
    history = [
        {"theme": "politics", "removed_at_stage": "2 agent"},
        {"theme": "rain", "removed_at_stage": "1 code"},
    ]
    candidates = {
        "politics": {
            "archive_genres": "drama",
            "story_words": "election; rally",
            "people": "",
        },
        "rain": {"archive_genres": "drama", "story_words": "rain", "people": ""},
    }
    plan = {"accepted": [{"theme": "death"}], "skipped": [], "open_slot_percent": 60.0}
    added = rescue(plan, pool, history, candidates, titles, usable, RULE, n=2)
    assert len(added) == 29 and "T0" not in {
        r["title_id"] for r in added
    }  # 29 x 160 min = 77 h, 46% of the week
    accepted = plan["accepted"]
    rescued = plan["rescued"]
    assert isinstance(accepted, list) and isinstance(rescued, list)
    assert (
        accepted[-1]["theme"] == "politics"
        and rescued[0]["share_percent"] > 20
        and plan["open_slot_percent"] == 0.0
    )
    few = {
        "accepted": [],
        "skipped": [],
        "open_slot_percent": 40.0,
    }  # too few titles: not rescued, the open slot stays
    assert rescue(few, [], history, candidates, titles[:5], usable, RULE, n=2) == []
    not_rescued = few["not_rescued"]
    assert isinstance(not_rescued, list)
    assert not_rescued[0]["theme"] == "politics" and few["open_slot_percent"] == 40.0


def test_the_brief_states_the_rules_the_plan_and_the_break_calculation() -> None:
    import csv
    import json

    from fastlib.agent_brief import build_brief, build_prompt

    text = build_brief("FC01")
    out = Path(__file__).resolve().parent.parent / "data/out/out"
    pool = list(csv.DictReader((out / "FC01_schedule_pool_stage6.csv").open()))
    plan = json.loads((out / "FC01_plan_themes_stage6.json").read_text())
    assert (
        "exactly ONE theme" in text
        and "Weekend peak" in text
        and "2026-12-13 (Sunday)" in text
        and "2026-12-19 (Saturday)" in text
    )
    assert all(
        f"| {a['theme']} | yes |" in text for a in plan["accepted"]
    )  # every planned theme is in the table
    assert f"hold {sum(r['in_plan'] == 'yes' for r in pool)} titles" in text
    assert (
        "| 15/10 | 15 min | 10 min | 20 |" in text and "(7 breaks)" in text
    )  # the break rule worked out for a film
    assert all(f"Skipped: {s['theme']}" in text for s in plan["skipped"])
    prompt = build_prompt("FC01")
    assert (
        prompt.startswith("# Role")
        and "# The channel's brief" in prompt
        and text.splitlines()[0] in prompt
    )
