from __future__ import annotations

from datetime import date

from contract.block import make_context
from contract.store import Store

from .block import Input, RefreshMediaKpis


def _store() -> Store:
    store = Store()
    store.load_rows(
        "raw.viewing_monthly",
        [
            {
                "title_id": "T1",
                "genre": "drama",
                "territory": "IN",
                "month": "2026-01",
                "viewing_hours": 10.0,
            },
            {
                "title_id": "T1",
                "genre": "drama",
                "territory": "IN",
                "month": "2025-02",
                "viewing_hours": 5.0,
            },
            {
                "title_id": "T1",
                "genre": "drama",
                "territory": "IN",
                "month": "2025-01",
                "viewing_hours": 99.0,
            },  # too old
            {
                "title_id": "T1",
                "genre": "drama",
                "territory": "IN",
                "month": "2026-02",
                "viewing_hours": 99.0,
            },  # current month
            {
                "title_id": "T2",
                "genre": "drama",
                "territory": "IN",
                "month": "2026-01",
                "viewing_hours": 7.0,
            },
        ],
    )
    # T1 is catalogued as drama but is really a western; T2 is a drama
    store.write(
        "clean.title_genre",
        [
            {
                "title_id": "T1",
                "genre": "western",
                "catalogue_genre": "drama",
                "confidence": 1.0,
                "method": "x",
            },
            {
                "title_id": "T2",
                "genre": "drama",
                "catalogue_genre": "drama",
                "confidence": 1.0,
                "method": "x",
            },
        ],
    )
    return store


def test_keeps_the_twelve_months_before_as_of_and_uses_the_real_genre() -> None:
    store = _store()
    result = RefreshMediaKpis().run(
        Input(as_of_date=date(2026, 2, 1)), make_context(store=store)
    )
    assert result.output.rows == 3
    rows = store.query(
        "SELECT genre, month, viewing_hours FROM clean.viewing_monthly ORDER BY title_id, month"
    )
    assert [(r["genre"], r["month"]) for r in rows] == [
        ("western", "2025-02"),
        ("western", "2026-01"),
        ("drama", "2026-01"),
    ]


def test_monthly_kpi_table_is_rebuilt_by_genre() -> None:
    store = _store()
    RefreshMediaKpis().run(
        Input(as_of_date=date(2026, 2, 1)), make_context(store=store)
    )
    got = {
        r["genre"]: (r["viewing_hours"], r["titles"])
        for r in store.query(
            "SELECT * FROM kpi.viewing_genre_month WHERE month = '2026-01'"
        )
    }
    assert got == {"western": (10.0, 1), "drama": (7.0, 1)}
