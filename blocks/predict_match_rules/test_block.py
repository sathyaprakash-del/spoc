from __future__ import annotations

from contract.block import make_context

from .block import MatchRulesInput, MatchRulesOutput, PredictMatchRules

EVENT = {
    "event_id": "E1",
    "date": "2027-01-14",
    "name": "Pongal",
    "kind": "festival",
    "language": "ta",
    "state": "IN-TN",
    "suggested_note": "harvest and family",
}
THEMES = [
    {
        "theme": "family",
        "description": "Family stories",
        "story_words": "reunion",
        "hours": 58.0,
        "planned": False,
    },
    {
        "theme": "death",
        "description": "Tributes",
        "story_words": "sacrifice",
        "hours": 90.0,
        "planned": True,
    },
]


def run(
    settings: dict[str, object] | None = None, event: dict[str, str] = EVENT
) -> MatchRulesOutput:
    inputs = MatchRulesInput(
        events=[{"channel_id": "FC01", "events": [event]}],
        themes=[{"channel_id": "FC01", "themes": THEMES}],
    )
    return PredictMatchRules().run(inputs, make_context(settings=settings or {})).output


def test_a_theme_that_shares_words_with_the_event_is_picked() -> None:
    pick = run().rule_picks[0].picks[0]
    assert pick.themes == ["family"] and pick.why == "shares words with the event"


def test_an_event_nothing_fits_gets_no_theme_and_a_longer_minimum_word_drops_matches() -> (
    None
):
    assert (
        run(event={**EVENT, "name": "Zzz", "kind": "x", "suggested_note": "qqq"})
        .rule_picks[0]
        .picks[0]
        .themes
        == []
    )
    assert run({"predict_min_word_length": 8}).rule_picks[0].picks[0].themes == []
