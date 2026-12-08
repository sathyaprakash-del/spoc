from __future__ import annotations

from datetime import date

from contract.block import make_context
from contract.store import Store

from .block import SpotThemes, SpotThemesInput


def _store() -> Store:
    store = Store()
    store.write(
        "kpi.topic_uplift",
        [
            {
                "topic": "90s sci-fi",
                "territory": "IN",
                "latest": 60.0,
                "mean_window": 30.0,
                "uplift": 2.0,
            },
            {
                "topic": "90s sci-fi",
                "territory": "GB",
                "latest": 31.0,
                "mean_window": 30.0,
                "uplift": 1.03,
            },
            {
                "topic": "80s drama",
                "territory": "IN",
                "latest": 45.0,
                "mean_window": 30.0,
                "uplift": 1.49,
            },
        ],
    )
    store.write(
        "kpi.ad_latest",
        [{"genre": "sci-fi", "territory": "IN", "fill_rate": 0.5, "cpm": 200.0}],
    )
    store.load_rows(
        "raw.topics",
        [
            {
                "topic": "90s sci-fi",
                "genre": "sci-fi",
                "year_from": 1990,
                "year_to": 1999,
            },
            {
                "topic": "80s drama",
                "genre": "drama",
                "year_from": 1980,
                "year_to": 1989,
            },
        ],
    )
    store.load_rows(
        "raw.events",
        [
            {
                "event_id": "E1",
                "date": "2026-01-05",
                "territory": "IN",
                "kind": "award",
                "related_topic": "90s sci-fi",
            }
        ],
    )
    return store


def test_only_trending_topics_become_themes() -> None:
    result = SpotThemes().run(
        SpotThemesInput(as_of_date=date(2026, 1, 12)), make_context(store=_store())
    )
    themes = result.output.themes
    assert [(t.territory, t.topic) for t in themes] == [("IN", "90s sci-fi")]
    t = themes[0]
    assert (t.genres, t.year_from, t.year_to) == (["sci-fi"], 1990, 1999)
    assert t.event_ids == ["E1"]
    assert t.ad_demand == {"sci-fi": 100.0}
    assert result.output.considered == 3


def test_lower_threshold_adds_the_near_miss() -> None:
    ctx = make_context(store=_store(), settings={"min_uplift": 1.4})
    result = SpotThemes().run(SpotThemesInput(as_of_date=date(2026, 1, 12)), ctx)
    assert len(result.output.themes) == 2
