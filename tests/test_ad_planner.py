import json

from contract.model import FakeModel  # noqa: E402
from fastlib import ad_planner  # noqa: E402

DEMAND = {
    "fill_rate": {"prime time": 0.9},
    "extra_over_expected": 2,
    "min_share_of_expected": 0.8,
}


TIERS = {
    "tiers": {
        "gold": {"price": 300},
        "silver": {"price": 180},
        "bronze": {"price": 100},
    },
    "peak_dayparts": ["prime time"],
    "peak_mix": {"gold": 0.6, "silver": 0.3, "bronze": 0.1},
    "offpeak_mix": {"gold": 0.1, "silver": 0.3, "bronze": 0.6},
    "tolerance": 0.15,
}
SCHEDULE = [
    {"kind": "film", "date": "d", "title_id": "T1", "title": "A", "theme": "x", "start": "0", "end": "60", "daypart": "prime time"},
    {"kind": "episode", "date": "d", "title_id": "T2", "title": "B", "theme": "x", "start": "60", "end": "90", "daypart": "prime time"},
]  # fmt: skip
BREAKS = [
    {"title_id": "T1", "title": "A", "break_no": str(i + 1), "start": str(s), "start_clock": "c", "ad_spots": "20", "daypart": "prime time"}
    for i, s in enumerate((15, 40))
]  # fmt: skip


def test_rule_mix_puts_more_ads_first_and_stays_under_the_cap() -> None:
    first, middle, last = ad_planner.rule_mix(20, 0.9, 2)
    assert first >= middle >= last and first <= ad_planner.cap(20, 0.9, 2) == 20


def test_without_a_model_every_break_gets_the_rule_mix_and_episodes_are_skipped() -> (
    None
):
    rows = ad_planner.plan(SCHEDULE, BREAKS, DEMAND, TIERS, None)
    assert [r["title_id"] for r in rows] == ["T1", "T1"]
    assert all(r["ads"] + r["promos"] == 20 and r["source"] == "rule" for r in rows)


def test_a_valid_agent_answer_is_used_and_a_bad_one_falls_back() -> None:
    good = {"films": [{"id": "T1@0", "first": 18, "middle": 15, "last": 4}]}
    rows = ad_planner.plan(
        SCHEDULE,
        BREAKS,
        DEMAND,
        TIERS,
        FakeModel([json.dumps({"tool": "final_answer", "args": good})]),
        "p",
    )
    assert [(r["ads"], r["source"]) for r in rows] == [(18, "agent"), (4, "agent")]
    bad = {"films": [{"id": "T1@0", "first": 99, "middle": 1, "last": 1}]}
    rows = ad_planner.plan(
        SCHEDULE,
        BREAKS,
        DEMAND,
        TIERS,
        FakeModel([json.dumps({"tool": "final_answer", "args": bad})]),
        "p",
    )
    assert all(r["source"] == "rule" for r in rows)


def test_tier_split_adds_up_and_follows_the_peak_mix() -> None:
    peak_mix = TIERS["peak_mix"]
    assert isinstance(peak_mix, dict)
    n = ad_planner.split_ads(19, peak_mix)
    assert sum(n.values()) == 19 and n["gold"] > n["silver"] > n["bronze"]
    off = ad_planner.split_ads(19, ad_planner.target_mix("late night", TIERS))
    assert off["bronze"] > off["gold"]


def test_the_agent_mix_must_stay_within_the_tolerance_else_the_plan_mix_is_used() -> (
    None
):
    ok = {
        "films": [
            {
                "id": "T1@0",
                "first": 18,
                "middle": 15,
                "last": 4,
                "gold": 0.7,
                "silver": 0.2,
                "bronze": 0.1,
            }
        ]
    }
    rows = ad_planner.plan(
        SCHEDULE,
        BREAKS,
        DEMAND,
        TIERS,
        FakeModel([json.dumps({"tool": "final_answer", "args": ok})]),
        "p",
    )
    assert rows[0]["mix_source"] == "agent" and rows[0]["gold"] in (
        12,
        13,
    )  # 18 ads * 0.7 = 12.6
    far = {
        "films": [
            {
                "id": "T1@0",
                "first": 18,
                "middle": 15,
                "last": 4,
                "gold": 0.1,
                "silver": 0.1,
                "bronze": 0.8,
            }
        ]
    }
    rows = ad_planner.plan(
        SCHEDULE,
        BREAKS,
        DEMAND,
        TIERS,
        FakeModel([json.dumps({"tool": "final_answer", "args": far})]),
        "p",
    )
    assert (
        rows[0]["mix_source"] == "plan"
        and rows[0]["ads"] == 18
        and rows[0]["revenue"] > 0
    )


def test_a_peak_airing_with_too_few_ads_is_refused_and_gets_the_rule_mix() -> None:
    assert (
        ad_planner.floor_of(20, 0.9, 0.8, True) == 14
        and ad_planner.floor_of(20, 0.9, 0.8, False) == 0
    )
    few = {"films": [{"id": "T1@0", "first": 3, "middle": 3, "last": 0}]}
    rows = ad_planner.plan(
        SCHEDULE,
        BREAKS,
        DEMAND,
        TIERS,
        FakeModel([json.dumps({"tool": "final_answer", "args": few})]),
        "p",
    )
    assert rows[0]["source"] == "rule" and rows[0]["ads"] >= 14
