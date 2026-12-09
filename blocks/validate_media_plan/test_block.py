from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from contract.block import make_context
from contract.store import Store

from .block import Input, ValidateMediaPlan

LS, LE = date(2026, 2, 8), date(2026, 2, 14)
START = datetime.combine(LS, datetime.min.time())
END = datetime.combine(LE + timedelta(days=1), datetime.min.time())
SLOT = (
    1380 + 6 * 23
)  # a 23-hour film plus ad time: longer than 24 hours, so it can repeat daily


def _store() -> Store:
    store = Store()
    store.load_rows(
        "raw.titles",
        [
            {
                "title_id": "T1",
                "series_id": None,
                "episode_no": None,
                "duration_min": 1380,
            },
            {
                "title_id": "T2",
                "series_id": None,
                "episode_no": None,
                "duration_min": 100,
            },
        ],
    )
    store.load_rows(
        "raw.rights_queue",
        [{"title_id": "T1", "territory": "IN"}, {"title_id": "T2", "territory": "IN"}],
    )
    store.load_rows("raw.costs", [{"key": "ad_minutes_per_hour", "value": 6}])
    return store


def _schedule() -> list[dict[str, Any]]:
    rows, clock = [], START
    while clock < END:
        stop = min(clock + timedelta(minutes=SLOT), END)
        rows.append(
            {
                "channel_id": "CH001",
                "title_id": "T1",
                "start_ts": clock.strftime("%Y-%m-%dT%H:%M"),
                "end_ts": stop.strftime("%Y-%m-%dT%H:%M"),
            }
        )
        clock = stop
    return rows


def _run(schedule: list[dict[str, Any]], title_ids: list[str] | None = None) -> Any:
    inputs = Input(
        channels=[
            {
                "channel_id": "CH001",
                "territory": "IN",
                "title_ids": title_ids or ["T1"],
                "decision": "go",
            }
        ],
        schedule=schedule,
        plans=[
            {
                "channel_id": "CH001",
                "feasible": True,
                "slot_hours": 25.3,
                "reason": "ok",
            }
        ],
        rights=[
            {"title_id": "T1", "territory": "IN", "rights": "cleared"},
            {"title_id": "T2", "territory": "IN", "rights": "not_cleared"},
        ],
        launch_start=LS,
        launch_end=LE,
    )
    return ValidateMediaPlan().run(inputs, make_context(store=_store())).output


def test_a_correct_continuous_schedule_passes() -> None:
    out = _run(_schedule())
    assert out.issues == [] and out.plans[0]["feasible"] is True
    assert len(out.schedule) == len(_schedule())


def test_a_gap_holds_the_plan_and_drops_its_rows() -> None:
    rows = _schedule()
    del rows[2]
    out = _run(rows)
    assert out.plans[0]["feasible"] is False and out.schedule == []
    assert "Gap" in out.plans[0]["reason"]


def test_an_uncleared_or_unselected_title_holds_the_plan() -> None:
    rows = _schedule()
    rows[0] = {**rows[0], "title_id": "T2"}
    out = _run(rows, title_ids=["T1", "T2"])
    assert out.plans[0]["feasible"] is False
    assert "uncleared" in out.plans[0]["reason"]


def test_a_schedule_that_stops_early_is_not_complete() -> None:
    out = _run(_schedule()[:-1])
    assert out.plans[0]["feasible"] is False
    assert "complete seven-day" in out.plans[0]["reason"]
