from __future__ import annotations

from datetime import date, datetime, timedelta

from contract.block import make_context
from contract.store import Store

from .block import ScheduleChannel, ScheduleChannelInput, slot_minutes

LS, LE = date(2026, 2, 1), date(2026, 2, 7)


def _store(n_films: int, film_min: int = 120) -> Store:
    store = Store()
    rows: list[dict[str, object]] = [
        {
            "title_id": f"F{i:02d}",
            "series_id": "",
            "episode_no": None,
            "duration_min": film_min,
        }
        for i in range(n_films)
    ]
    rows += [
        {"title_id": f"E{n}", "series_id": "S1", "episode_no": n, "duration_min": 45}
        for n in (1, 2, 4)
    ]
    store.load_rows("raw.titles", rows)
    store.load_rows("raw.costs", [{"key": "ad_minutes_per_hour", "value": 6}])
    return store


def _run(store: Store, ids: list[str]):  # type: ignore[no-untyped-def]
    inputs = ScheduleChannelInput.model_validate(
        {
            "channels": [{"channel_id": "CH1", "territory": "IN", "title_ids": ids}],
            "launch_start": LS,
            "launch_end": LE,
        }
    )
    return ScheduleChannel().run(inputs, make_context(store=store)).output


def test_slot_length_counts_ad_time_per_started_hour() -> None:
    assert slot_minutes(120, 6) == 132
    assert slot_minutes(45, 6) == 51
    assert slot_minutes(61, 6) == 73


def test_schedule_is_continuous_ordered_and_respects_24h() -> None:
    ids = [f"F{i:02d}" for i in range(14)] + ["E1", "E2", "E4"]
    out = _run(_store(14), ids)
    slots = out.schedule
    fmt = "%Y-%m-%dT%H:%M"
    assert (
        slots[0].start_ts == "2026-02-01T00:00"
        and slots[-1].end_ts == "2026-02-08T00:00"
    )
    for a, b in zip(slots, slots[1:], strict=False):
        assert a.end_ts == b.start_ts
    starts: dict[str, list[datetime]] = {}
    for s in slots:
        starts.setdefault(s.title_id, []).append(datetime.strptime(s.start_ts, fmt))
    for times in starts.values():
        for a, b in zip(times, times[1:], strict=False):
            assert b - a >= timedelta(hours=24)
    episodes = [s.title_id for s in slots if s.title_id.startswith("E")]
    assert episodes[:6] == ["E1", "E2", "E4", "E1", "E2", "E4"]
    plan = out.plans[0]
    assert plan.feasible and plan.skipped_episodes == [
        "S1 episode 3 (missing from the catalogue)"
    ]


def test_a_channel_under_24_hours_gets_no_schedule() -> None:
    out = _run(_store(5), [f"F{i:02d}" for i in range(5)])
    assert out.schedule == []
    assert not out.plans[0].feasible and "less than 24 h" in out.plans[0].reason
