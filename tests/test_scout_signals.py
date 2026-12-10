"""scout.signals: state attribution, parsing and scoring, on the real examples seen live."""

import json

import pytest

from scout.signals import (
    attribute_state,
    combine,
    growth_score,
    parse_apify_results,
    parse_news,
    parse_regions,
)

REGIONS = json.dumps(
    {"regions": [
        {"region": "Andhra Pradesh", "geo_code": "IN-AP", "values": {"Pushpa 2": 100}},
        {"region": "Telangana", "geo_code": "IN-TG", "values": {"Pushpa 2": 58}},
        {"region": "Tamil Nadu", "geo_code": "IN-TN", "values": {"Pushpa 2": 43}},
    ]}
)  # fmt: skip


def test_regions_are_parsed() -> None:
    assert parse_regions(REGIONS) == {"IN-AP": 100, "IN-TG": 58, "IN-TN": 43}
    assert parse_regions("not json") == {}


def test_a_telugu_topic_strongest_in_andhra_is_placed_there() -> None:
    r = attribute_state("te", parse_regions(REGIONS), [])
    assert r.region_code == "IN-AP" and not r.ambiguous and r.confidence >= 0.7
    assert r.signals["google_trends"] == {"IN-TG": 58, "IN-AP": 100}


def test_two_close_telugu_states_are_ambiguous_not_guessed() -> None:
    r = attribute_state("te", {"IN-AP": 100, "IN-TG": 98}, [])
    assert r.region_code == "IN-AP|IN-TG" and r.ambiguous


def test_a_state_news_section_can_separate_the_two_states() -> None:
    r = attribute_state("te", {"IN-AP": 60, "IN-TG": 62}, ["IN-AP"])
    assert (
        r.region_code == "IN-AP"
    )  # without the news signal neither state would reach 0.70


def test_language_alone_or_one_weak_signal_stays_country_level() -> None:
    assert attribute_state("ta", {}, []).region_code == "IN"
    assert attribute_state("ta", {}, ["IN-TN"]).region_code == "IN"  # 0.3 + 0.4 -> 0.58
    assert (
        attribute_state("ta", {"IN-TN": 20}, []).region_code == "IN"
    )  # index below 30 is ignored


def test_a_tamil_topic_strong_in_tamil_nadu_is_placed_there() -> None:
    r = attribute_state("ta", {"IN-TN": 88}, [])
    assert r.region_code == "IN-TN" and r.confidence == pytest.approx(0.76, abs=0.01)


def test_an_unknown_language_gets_no_state() -> None:
    assert attribute_state("fr", {"IN-TN": 100}, []).region_code == "IN"


def test_news_and_apify_output_are_parsed() -> None:
    news = json.dumps(
        {
            "articles_total": 92,
            "headlines": [
                {"title": "T", "publisher": "P", "url": "https://x", "published": "d"}
            ],
        }
    )
    assert parse_news(news) == (
        92,
        [{"title": "T", "publisher": "P", "url": "https://x", "published": "d"}],
    )
    inner = json.dumps(
        [{"searchResult": {"title": "A", "description": "B", "url": "https://a.com/1"}}]
    )
    assert parse_apify_results(json.dumps({"body": inner})) == [
        {"title": "A", "description": "B", "url": "https://a.com/1"}
    ]
    cut = '{"body":"[{\\"searchResult\\":{\\"title\\":\\"A \\\\u0b95\\",\\"description\\":\\"B\\",\\"url\\":\\"https://a.com/1\\"},\\"metad'
    assert parse_apify_results(cut)[0]["url"] == "https://a.com/1"


def test_growth_scores_are_continuous_not_tied() -> None:
    a = growth_score(4000, 0, 10, 10)
    b = growth_score(1500, 0, 10, 10)
    c = growth_score(4000, 0, 4, 10)
    assert a > b and a > c and 0 < b < 100
    assert growth_score(1000, 1000, 5, 10) == 0.0


def test_combine_rescales_the_weights_it_has() -> None:
    assert combine({"a": (100.0, 30), "b": (0.0, 25)}) == pytest.approx(54.5, abs=0.1)
    assert combine({"a": (80.0, 10)}) == 80.0
    assert combine({}) == 0.0


def test_trending_rss_is_parsed_and_matched_to_topic_names() -> None:
    from scout.signals import matches_query, parse_trending_rss

    rss = (
        "<rss><channel><item><title>makkal kaavalan</title><ht:approx_traffic>2000+</ht:approx_traffic>"
        "<ht:news_item_title>CBFC row &amp; more</ht:news_item_title>"
        "<ht:news_item_url>https://www.thehindu.com/a.ece</ht:news_item_url>"
        "<ht:news_item_source>The Hindu</ht:news_item_source></item></channel></rss>"
    )
    items = parse_trending_rss(rss)
    assert items[0].query == "makkal kaavalan" and items[0].traffic == "2000+"
    assert (
        items[0].news_title == "CBFC row & more" and items[0].news_source == "The Hindu"
    )
    assert matches_query(["Makkal Kaavalan"], "makkal kaavalan")
    assert matches_query(
        ["Makkal Kaavalan"], "makkal kaavalan box office"
    )  # the query contains the name
    assert not matches_query(["Tiger"], "tig")  # too short to match
    assert not matches_query(["Warren Buffett"], "dhanush")


def test_a_state_trending_list_places_the_state_with_the_language_prior() -> None:
    r = attribute_state("ta", {}, [], ["IN-TN"])
    assert r.region_code == "IN-TN" and r.signals["state_trending"] == ["IN-TN"]
    assert (
        attribute_state("te", {}, [], ["IN-TG"]).region_code == "IN-TG"
    )  # 0.3 + 0.6 -> 0.72
    assert (
        attribute_state("ta", {}, [], ["IN-TG"]).region_code == "IN"
    )  # not a Tamil candidate state


def test_wikipedia_and_wikidata_facts_are_parsed() -> None:
    from scout.signals import parse_wikidata_dates, parse_wikipedia_facts

    page = {
        "extract": " A  film. ",
        "revisions": [{}, {}, {}],
        "pageprops": {"wikibase_item": "Q9"},
    }
    facts = parse_wikipedia_facts(json.dumps({"query": {"pages": {"1": page}}}))
    assert (facts.intro, facts.edits, facts.wikidata_id) == ("A film.", 3, "Q9")
    claims = {
        "P570": [
            {"mainsnak": {"datavalue": {"value": {"time": "+2026-12-05T00:00:00Z"}}}}
        ],
        "P577": [
            {"mainsnak": {"datavalue": {"value": {"time": "+2026-00-00T00:00:00Z"}}}}
        ],  # no exact date
    }
    got = parse_wikidata_dates(
        json.dumps({"entities": {"Q9": {"claims": claims}}}), "Q9"
    )
    assert got == {"death": ["2026-12-05"], "release": []}
    assert parse_wikipedia_facts("not json").edits == 0
