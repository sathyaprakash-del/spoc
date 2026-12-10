from __future__ import annotations

from contract.block import make_context
from contract.store import Store

from .block import BuildChannels, BuildChannelsInput


def _store() -> Store:
    store = Store()
    store.load_rows(
        "raw.titles",
        [
            {"title_id": "T1", "genre": "sci-fi", "year": 1995},
            {
                "title_id": "T2",
                "genre": "drama",
                "year": 1996,
            },  # catalogue wrong: really sci-fi
            {"title_id": "T3", "genre": "sci-fi", "year": 2001},  # outside the years
            {"title_id": "T4", "genre": "sci-fi", "year": 1992},  # not cleared
        ],
    )
    store.write(
        "clean.title_genre",
        [{"title_id": t, "genre": g, "catalogue_genre": c, "confidence": 1.0, "method": "x"}
         for t, g, c in [("T1", "sci-fi", "sci-fi"), ("T2", "sci-fi", "drama"), ("T3", "sci-fi", "sci-fi"), ("T4", "sci-fi", "sci-fi")]],
    )  # fmt: skip
    store.load_rows(
        "raw.viewing_monthly",
        [{"title_id": "T1", "genre": "sci-fi", "territory": "IN", "month": "2025-12", "viewing_hours": 5.0},
         {"title_id": "T2", "genre": "drama", "territory": "IN", "month": "2025-12", "viewing_hours": 9.0}],
    )  # fmt: skip
    return store


def _inputs() -> BuildChannelsInput:
    return BuildChannelsInput.model_validate(
        {
            "themes": [{"theme_id": "IN:90s", "territory": "IN", "topic": "90s sci-fi", "genres": ["sci-fi"],
                        "year_from": 1990, "year_to": 1999, "uplift": 2.0}],
            "rights": [
                {"title_id": "T1", "territory": "IN", "rights": "cleared"},
                {"title_id": "T2", "territory": "IN", "rights": "cleared"},
                {"title_id": "T3", "territory": "IN", "rights": "cleared"},
                {"title_id": "T4", "territory": "IN", "rights": "not_cleared"},
                {"title_id": "T1", "territory": "GB", "rights": "cleared"},
            ],
        }
    )  # fmt: skip


def test_picks_cleared_titles_by_real_genre_and_years() -> None:
    result = BuildChannels().run(_inputs(), make_context(store=_store()))
    ch = result.output.channels[0]
    assert ch.title_ids == ["T1", "T2"]
    assert ch.channel_id == "CH001" and ch.territory == "IN"


def test_catalogue_genre_misses_the_mislabelled_title_and_cap_keeps_the_most_viewed() -> (
    None
):
    result = BuildChannels().run(
        _inputs(), make_context(store=_store(), settings={"genre_source": "catalogue"})
    )
    assert result.output.channels[0].title_ids == ["T1"]
    capped = BuildChannels().run(
        _inputs(), make_context(store=_store(), settings={"max_titles": 1})
    )
    assert capped.output.channels[0].title_ids == ["T2"]


def _regional_store(region: str, language: str = "te") -> Store:
    store = _store()
    store.load_rows(
        "raw.topic_region",
        [{"topic": "90s sci-fi", "language": language, "region_code": region}],
    )
    store.load_rows(
        "raw.titles_regional",
        [{"title_id": "T1", "language": "te"}, {"title_id": "T2", "language": "ta"}],
    )  # fmt: skip
    store.load_rows(
        "raw.title_rights_scope",
        [{"title_id": "T1", "states": "IN-TG", "fast_allowed": "yes"},
         {"title_id": "T2", "states": "IN-ALL", "fast_allowed": "yes"}],
    )  # fmt: skip
    return store


def _titles(region: str, language: str = "te") -> list[str]:
    result = BuildChannels().run(
        _inputs(), make_context(store=_regional_store(region, language))
    )
    return result.output.channels[0].title_ids


def test_language_and_state_rule() -> None:
    assert _titles("IN-TG") == ["T1"]  # T2 is Tamil
    assert _titles("IN-TG", "ta") == ["T2"]
    assert _titles("IN-AP") == []  # T1 is limited to Telangana
    assert _titles("IN") == []  # state unknown: the state-limited title stays off
    assert _titles("IN-AP|IN-TG") == ["T1"]  # either candidate state is enough


def test_rule_is_off_without_the_extension_tables() -> None:
    result = BuildChannels().run(_inputs(), make_context(store=_store()))
    assert result.output.channels[0].title_ids == ["T1", "T2"]
