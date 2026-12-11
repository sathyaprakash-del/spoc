"""scan_moments: the model names moments per territory; the calendar is the fallback."""

from __future__ import annotations

import json
from datetime import date, timedelta

from contract.block import make_context
from contract.model import FakeModel
from contract.store import Store

from .block import ScanMoments, ScanMomentsInput, WeekIn

START = date(2026, 3, 1)
WEEKS = [
    WeekIn(
        week=k,
        start=START + timedelta(weeks=k - 3),
        end=START + timedelta(weeks=k - 3, days=6),
    )
    for k in (3, 4, 5)
]
CAL = [
    {
        "name": "Spring Lantern Festival",
        "month_day": "03-20",
        "territories": ["IN"],
        "genres": ["family"],
        "lift": 1.5,
    }
]


def _store() -> Store:
    store = Store()
    store.load_rows(
        "raw.territories", [{"territory_code": "IN"}, {"territory_code": "FR"}]
    )
    store.load_rows(
        "raw.topics",
        [
            {"topic": "90s family", "genre": "family"},
            {"topic": "80s war", "genre": "war"},
        ],
    )
    return store


def _run(model: FakeModel | None = None, **settings: object):  # type: ignore[no-untyped-def]
    ctx = make_context(
        store=_store(), model=model, settings={"calendar": CAL, **settings}
    )
    return ScanMoments().run(ScanMomentsInput(weeks=WEEKS), ctx).output


def test_without_a_model_the_calendar_is_used() -> None:
    out = _run(use_model=True)
    assert out.model_calls == 0 and out.territories_by_calendar == 2
    [m] = out.moments
    assert (m.territory, m.week, m.name, m.source, m.lift) == (
        "IN",
        5,
        "Spring Lantern Festival",
        "calendar",
        1.5,
    )


def test_the_model_names_moments_and_unknown_genres_and_weeks_are_dropped() -> None:
    reply_fr = json.dumps(
        {
            "moments": [
                {
                    "week": 4,
                    "name": "Cup final",
                    "kind": "sports",
                    "boost_genres": ["war", "made-up-genre"],
                    "avoid_genres": [],
                    "busy_elsewhere": True,
                    "reason": "Most people watch the final.",
                },
                {"week": 99, "name": "Out of range", "reason": "x"},
            ]
        }
    )
    reply_in = json.dumps(
        {
            "moments": [
                {
                    "week": 5,
                    "name": "Holi",
                    "kind": "festival",
                    "boost_genres": ["family"],
                    "reason": "Family festival.",
                }
            ]
        }
    )
    # territories are asked in sorted order: FR, then IN
    model = FakeModel([reply_fr, reply_in])
    out = _run(model, use_model=True, max_model_calls=5)
    assert out.model_calls == 2 and out.territories_by_model == 2
    by = {(m.territory, m.name): m for m in out.moments}
    final = by[("FR", "Cup final")]
    assert (
        final.boost_genres == ["war"]
        and final.busy_elsewhere
        and final.source == "model"
    )
    assert ("FR", "Out of range") not in by
    assert by[("IN", "Holi")].lift is None  # the model never sets the size


def test_the_call_cap_sends_the_rest_to_the_calendar() -> None:
    model = FakeModel([json.dumps({"moments": []})])
    out = _run(model, use_model=True, max_model_calls=1)
    assert out.model_calls == 1
    assert out.territories_by_model == 1 and out.territories_by_calendar == 1
    assert [m.source for m in out.moments] == ["calendar"]  # IN from the calendar


def test_a_failed_call_falls_back_to_the_calendar() -> None:
    model = FakeModel(["not json", "still not json", "nope", "no"])
    out = _run(model, use_model=True, max_model_calls=2)
    assert out.territories_by_calendar == 2
    assert [m.name for m in out.moments] == ["Spring Lantern Festival"]
