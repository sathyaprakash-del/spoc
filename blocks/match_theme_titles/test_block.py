from __future__ import annotations

from contract.block import make_context
from contract.store import Store

from .block import MatchInput, MatchThemeTitles, rights_of

THEME = {
    "rank": "1", "theme": "police", "trends": "Makkal Kaavalan", "films": "Makkal Kaavalan", "actors": "K Manikandan",
    "directors": "", "trend_score": "70", "interest": "40", "archive_genres": "crime; action",
    "story_words": "police; inspector; murder", "checked": "verified", "evidence": "headline",
}  # fmt: skip


def _title(
    tid: str,
    kind: str,
    title: str,
    synopsis: str,
    cast: str = "A B",
    series: str = "",
    genre: str = "crime",
) -> dict[str, object]:
    return {
        "title_id": tid, "kind": kind, "series_id": series, "episode_no": "", "title": title, "language": "ta",
        "release_year": "2001", "genre": genre, "cast": cast, "synopsis": synopsis,
    }  # fmt: skip


def _store() -> Store:
    store = Store()
    store.load_rows("raw.trend_themes", [THEME])
    store.load_rows(
        "raw.titles_regional",
        [
            _title(
                "T1",
                "film",
                "Night Inspector",
                "An inspector hunts a murder in the city.",
            ),
            _title(
                "T2",
                "film",
                "Garden Song",
                "Two sisters plant a garden.",
                genre="family",
            ),
            _title(
                "T3",
                "film",
                "Cast Match",
                "Something quiet.",
                cast="K Manikandan",
                genre="drama",
            ),
            _title(
                "T4",
                "episode",
                "Beat Cop Ep 1",
                "A police constable on night duty.",
                series="S1",
            ),
            _title(
                "T5",
                "episode",
                "Beat Cop Ep 2",
                "The police chief arrives.",
                series="S1",
            ),
        ],
    )
    return store


RIGHTS = [
    {"title_id": "T1", "territory": "IN", "rights": "cleared"},
    {"title_id": "T3", "territory": "IN", "rights": "not_cleared"},
    {"title_id": "T4", "territory": "IN", "rights": "cleared"},
    {"title_id": "T5", "territory": "IN", "rights": "unclear"},
]


def test_old_movies_and_shows_are_matched_by_story_genre_and_actor() -> None:
    ctx = make_context(store=_store())
    out = (
        MatchThemeTitles()
        .run(
            MatchInput(
                rights=RIGHTS, schedule=[{"title_id": "T1", "channel_id": "CH-1"}]
            ),
            ctx,
        )
        .output
    )
    by_key = {m["key"]: m for m in out.matches}
    assert set(by_key) == {"T1", "T3", "S1"}  # the garden title has no match
    assert (
        by_key["T1"]["kind"] == "movie"
        and by_key["T1"]["slot"] == "in channel"
        and by_key["T1"]["channel_id"] == "CH-1"
    )
    assert "actor K Manikandan" in by_key["T3"]["why"]
    assert (
        by_key["T3"]["slot"] == "no slot: rights"
    )  # the actor matches but the rights are not cleared
    show = by_key["S1"]
    assert (
        show["kind"] == "show" and show["title"] == "Beat Cop" and show["episodes"] == 2
    )
    assert show["rights"] == "partly cleared" and show["slot"] == "ready for a slot"
    assert all(m["evidence"] for m in out.matches)


def test_no_themes_means_no_matches() -> None:
    store = Store()
    out = (
        MatchThemeTitles()
        .run(MatchInput(rights=[], schedule=[]), make_context(store=store))
        .output
    )
    assert out.matches == [] and out.themes == 0


def test_rights_of_a_show_counts_its_cleared_episodes() -> None:
    rights = {("A", "IN"): "cleared", ("B", "IN"): "cleared"}
    assert rights_of(["A", "B"], rights, "IN") == ("cleared", 2)
    assert rights_of(["A", "C"], rights, "IN")[0] == "partly cleared"
    assert rights_of(["Z"], rights, "IN")[0] == "not queued"


def test_a_genre_only_match_is_never_ready_for_a_slot_even_when_cleared() -> None:
    store = Store()
    store.load_rows(
        "raw.trend_themes",
        [{**THEME, "story_words": "zzzz", "archive_genres": "crime"}],
    )  # no synopsis has this word
    store.load_rows(
        "raw.titles_regional",
        [_title("T1", "film", "Plain Crime", "Something happens.", genre="crime")],
    )
    out = (
        MatchThemeTitles()
        .run(
            MatchInput(
                rights=[{"title_id": "T1", "territory": "IN", "rights": "cleared"}],
                schedule=[],
            ),
            make_context(store=store),
        )
        .output
    )
    assert out.matches[0]["why"].endswith("genre match only, no story word matched")
    assert out.matches[0]["slot"] == "genre match only: not offered"


def test_an_invented_theme_is_matched_only_when_the_run_opts_in() -> None:
    def matched(settings: dict[str, object]) -> int:
        store = _store()
        store.load_rows("raw.trend_themes", [THEME | {"origin": "dummy"}])
        ctx = make_context(store=store, settings=settings)
        out = MatchThemeTitles().run(MatchInput(rights=RIGHTS, schedule=[]), ctx).output
        return len(out.matches)

    assert matched({}) == 0
    assert matched({"allow_invented_themes": True}) > 0
