from __future__ import annotations

from collections.abc import Mapping

import pytest

from contract.block import BlockResult, make_context
from contract.store import Store

from .block import (
    CheckTrendRun,
    CheckTrendRunInput,
    CheckTrendRunOutput,
    TrendGateError,
)

META = {
    "as_of_date": "2026-12-06",
    "params": {"launch_offset_days": 7, "launch_days": 7},
    "live": {"signals": "live-only"},
}


def _store(
    run: Mapping[str, object] | None = None,
    meta: Mapping[str, object] | None = None,
    topics: int = 2,
    events: int = 3,
    region: bool = True,
    record: bool = True,
) -> Store:
    store = Store()
    store.meta = dict(META if meta is None else meta)
    if record:
        base = {
            "run_id": "R1", "status": "success", "collected_at": "2026-12-10T00:54:49", "checked_at": "2026-12-10T13:15:00",
            "built_at": "2026-12-10T13:15:02", "events_found": 5, "events_passed": 5, "events_rejected": 0,
            "topics_built": topics, "events_built": events, "min_state_confidence": 0.7,
        }  # fmt: skip
        store.load_rows("raw.trend_run", [{**base, **(run or {})}])
    store.load_rows(
        "raw.topics",
        [
            {"topic": f"T{i}", "genre": "drama", "year_from": 1990, "year_to": 2000}
            for i in range(topics)
        ],
    )
    store.load_rows("raw.events", [{"event_id": f"E{i}"} for i in range(events)])
    if region:
        store.load_rows(
            "raw.topic_region",
            [
                {"topic": f"T{i}", "language": "te", "region_code": "IN"}
                for i in range(topics)
            ],
        )
    return store


def _run(store: Store, **settings: object) -> BlockResult[CheckTrendRunOutput]:
    return CheckTrendRun().run(
        CheckTrendRunInput(), make_context(store=store, settings=dict(settings))
    )


def test_a_checked_and_built_run_passes() -> None:
    out = _run(_store()).output
    assert (
        out.verdict == "passed"
        and out.run_id == "R1"
        and out.topics == 2
        and out.events == 3
    )


@pytest.mark.parametrize(
    ("run", "needle"),
    [
        ({"status": "not_checked"}, "not_checked"),
        ({"events_passed": 0}, "passed no trend"),
        ({"checked_at": "2026-12-09T00:00:00"}, "in that order"),
        ({"built_at": "2026-12-10T00:00:00"}, "in that order"),
        ({"checked_at": ""}, "missing when"),
        ({"topics_built": 5}, "5 topics were built but the data has 2"),
        ({"events_built": 9}, "9 events were built but the data has 3"),
        (
            {
                "collected_at": "2026-10-01T00:00:00",
                "checked_at": "2026-10-01T00:00:01",
                "built_at": "2026-10-01T00:00:02",
            },
            "days older",
        ),
        (
            {
                "collected_at": "2026-12-30T00:00:00",
                "checked_at": "2026-12-30T00:00:01",
                "built_at": "2026-12-30T00:00:02",
            },
            "after the launch week",
        ),
    ],
)
def test_each_rule_stops_the_run_with_its_reason(
    run: dict[str, object], needle: str
) -> None:
    with pytest.raises(TrendGateError, match=needle):
        _run(_store(run))


def test_a_topic_without_a_state_record_stops_the_run() -> None:
    with pytest.raises(TrendGateError, match="topic_region"):
        _run(_store(region=False))


def test_every_reason_is_listed_not_just_the_first() -> None:
    with pytest.raises(TrendGateError) as err:
        _run(_store({"status": "not_checked", "events_passed": 0}))
    assert "not_checked" in str(err.value) and "passed no trend" in str(err.value)


def test_live_data_without_a_record_fails_but_a_seeded_dataset_is_skipped() -> None:
    with pytest.raises(TrendGateError, match="no trend_run record"):
        _run(_store(record=False))
    seeded = _run(_store(record=False, meta={"as_of_date": "2026-12-06"})).output
    assert seeded.verdict == "skipped"


def test_the_age_limit_is_a_setting() -> None:
    old = {
        "collected_at": "2026-11-01T00:00:00",
        "checked_at": "2026-11-01T00:00:01",
        "built_at": "2026-11-01T00:00:02",
    }
    with pytest.raises(TrendGateError, match="days older"):
        _run(_store(old))
    assert _run(_store(old), max_age_days=60).output.verdict == "passed"
    assert _run(_store(record=False), require=False).output.verdict == "skipped"
