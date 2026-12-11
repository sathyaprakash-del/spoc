"""demo/media_api/theme_flow.py: a theme with enough cleared titles gets a gap-free 7-day week and a money check."""

import csv
from pathlib import Path

from demo.media_api.theme_flow import build_flow


def _write(folder: Path, name: str, rows: list[dict[str, object]]) -> None:
    with (folder / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_theme_with_enough_cleared_titles_builds_a_week(tmp_path: Path) -> None:
    ids = [f"T{i}" for i in range(12)]
    _write(
        tmp_path, "trend_themes.csv", [{"rank": "1", "theme": "police", "names": ""}]
    )
    _write(
        tmp_path,
        "costs.csv",
        [
            {"key": k, "value": v}
            for k, v in {
                "impressions_per_viewing_hour": 12,
                "ad_minutes_per_hour": 6,
                "prep_cost_per_hour_cold": 1800,
                "prep_cost_per_hour_warm": 900,
                "stream_cost_per_channel_day": 100,
            }.items()
        ],
    )
    _write(
        tmp_path,
        "titles.csv",
        [
            {
                "title_id": t,
                "kind": "movie",
                "year": 2000,
                "genre": "crime",
                "duration_min": 120,
                "storage_tier": "warm",
            }
            for t in ids
        ],
    )
    _write(
        tmp_path,
        "viewing_monthly.csv",
        [
            {
                "title_id": ids[0],
                "genre": "crime",
                "territory": "IN",
                "month": "2026-06",
                "viewing_hours": 12000000,
            }
        ],
    )
    _write(
        tmp_path,
        "ad_demand_weekly.csv",
        [
            {
                "genre": "crime",
                "territory": "IN",
                "week": "2026-11-30",
                "fill_rate": 0.5,
                "cpm": 200,
            }
        ],
    )
    records = {
        "theme_matches": [
            {
                "theme_rank": 1,
                "kind": "movie",
                "key": t,
                "title": t,
                "title_ids": [t],
                "territory": "IN",
                "agent_check": "fits",
            }
            for t in ids
        ],
        "rights": [
            {
                "title_id": t,
                "territory": "IN",
                "rights": "cleared",
                "clause_refs": ["C1 §1"],
            }
            for t in ids
        ],
    }
    flow = build_flow(
        tmp_path,
        {"as_of_date": "2026-12-06", "params": {"launch_offset_days": 7}},
        records,
        1,
    )
    assert (
        flow is not None and flow["schedule"]["enough"]
    )  # 12 x (120 + 12) min = 26.4 h
    days = flow["schedule"]["days"]
    assert [d["day"] for d in days] == [f"2026-12-{n}" for n in range(13, 20)]
    for d in days:  # every day is filled from 00:00 to 24:00, no gaps
        blocks = d["blocks"]
        assert blocks[0]["from_h"] == 0 and blocks[-1]["to_h"] == 24
        assert all(
            a["to_h"] == b["from_h"] for a, b in zip(blocks, blocks[1:], strict=False)
        )
    assert flow["money"]["go"] and flow["money"]["revenue"] > flow["money"]["cost"]


def test_only_the_best_fifteen_are_kept_and_ties_keep_serial_order(
    tmp_path: Path,
) -> None:
    ids = [f"T{i}" for i in range(20)]
    _write(
        tmp_path, "trend_themes.csv", [{"rank": "1", "theme": "police", "names": ""}]
    )
    _write(
        tmp_path,
        "costs.csv",
        [
            {"key": k, "value": 1}
            for k in (
                "impressions_per_viewing_hour",
                "ad_minutes_per_hour",
                "prep_cost_per_hour_cold",
                "prep_cost_per_hour_warm",
                "stream_cost_per_channel_day",
            )
        ],
    )
    _write(
        tmp_path,
        "titles.csv",
        [
            {
                "title_id": t,
                "kind": "movie",
                "year": 2000,
                "genre": "crime",
                "duration_min": 120,
                "storage_tier": "warm",
            }
            for t in ids
        ],
    )
    records = {
        "theme_matches": [
            {
                "theme_rank": 1,
                "kind": "movie",
                "key": t,
                "title": t,
                "title_ids": [t],
                "territory": "IN",
                "score": 5,
                "agent_check": "fits",
            }
            for t in ids
        ],
        "rights": [
            {"title_id": t, "territory": "IN", "rights": "cleared"} for t in ids
        ],
    }
    flow = build_flow(tmp_path, {"as_of_date": "2026-12-06"}, records, 1)
    assert flow is not None
    kept = [a["key"] for a in flow["archive"] if a["fit"]]
    assert kept == ids[:15]  # all scores tie, so the first 15 in list order stay
    assert all("best 15" in a["agent_note"] for a in flow["archive"] if not a["fit"])
