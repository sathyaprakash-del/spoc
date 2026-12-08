from __future__ import annotations

from contract.block import make_context
from contract.model import FakeModel
from contract.store import Store

from .block import InferGenre, InferGenreInput

SCI = [
    "starship android galaxy",
    "time machine wormhole starship",
    "alien signal android orbital",
    "robot galaxy wormhole",
]
ROM = [
    "love letter heartbreak",
    "wedding courtship heartbreak",
    "long-lost sweetheart letter",
    "monsoon kiss courtship",
]


def _store(wrong_synopsis: str = "starship and a robot cross the galaxy") -> Store:
    store = Store()
    rows = []
    n = 0
    for text in SCI * 8:
        n += 1
        rows.append({"title_id": f"T{n:03d}", "genre": "sci-fi", "synopsis": text})
    for text in ROM * 8:
        n += 1
        rows.append({"title_id": f"T{n:03d}", "genre": "romance", "synopsis": text})
    rows.append(
        {"title_id": "TX", "genre": "romance", "synopsis": wrong_synopsis}
    )  # catalogue is wrong
    store.load_rows("raw.titles", rows)
    store.load_rows(
        "raw.rights_queue",
        [
            {"title_id": "TX", "territory": "IN"},
            {"title_id": "T001", "territory": "IN"},
        ],
    )
    return store


def test_classifier_corrects_a_wrong_catalogue_genre() -> None:
    store = _store()
    result = InferGenre().run(InferGenreInput(), make_context(store=store))
    got = {r.title_id: r for r in result.output.results}
    assert got["TX"].true_genre == "sci-fi" and got["TX"].method == "classifier"
    assert got["T001"].true_genre == "sci-fi" and got["T001"].method == "catalogue"
    assert got["TX"].evidence[0].quote
    assert (
        store.query("SELECT genre FROM clean.title_genre WHERE title_id = 'TX'")[0][
            "genre"
        ]
        == "sci-fi"
    )


def test_catalogue_baseline_keeps_the_catalogue() -> None:
    result = InferGenre().run(
        InferGenreInput(),
        make_context(store=_store(), settings={"method": "catalogue"}),
    )
    assert {r.title_id: r.true_genre for r in result.output.results}["TX"] == "romance"
    assert result.output.changed == 0


def test_model_reads_unsure_titles_under_a_cap() -> None:
    store = _store(
        wrong_synopsis="a quiet story"
    )  # no signal: the classifier is unsure
    model = FakeModel(['{"picks": [{"title_id": "TX", "genre": "sci-fi"}]}'])
    ctx = make_context(
        store=store,
        model=model,
        settings={"use_model": True, "min_confidence": 0.99, "max_model_calls": 1},
    )
    result = InferGenre().run(InferGenreInput(), ctx)
    assert len(model.calls) == 1
    assert {r.title_id: r.true_genre for r in result.output.results}["TX"] == "sci-fi"
