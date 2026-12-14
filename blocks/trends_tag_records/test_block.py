from __future__ import annotations

import json

from contract.block import make_context
from contract.model import FakeModel, Model
from scout.themes import Record

from .block import TagRecordsInput, TagRecordsOutput, TrendsTagRecords


def record(i: str, text: str) -> Record:
    return Record(
        record=i, region="IN-TN", source="news", title=text, text=text, topic_id="T1"
    )


def run(
    records: list[Record],
    settings: dict[str, object] | None = None,
    model: Model | None = None,
) -> TagRecordsOutput:
    return (
        TrendsTagRecords()
        .run(
            TagRecordsInput(source_dir="data/out/live", records=records),
            make_context(settings=settings or {}, model=model),
        )
        .output
    )


def test_the_model_tags_a_record_and_the_avoid_list_drops_a_theme_word() -> None:
    reply = {
        "tags": [
            {
                "record": "N-A",
                "themes": ["police", "teaser"],
                "title_en": "A",
                "movie": "Film",
                "names": ["Ravi"],
            }
        ]
    }
    out = run(
        [record("N-A", "unseen text for this test")],
        {"use_cache": False},
        FakeModel([json.dumps(reply)]),
    )
    got = out.records[0]
    assert (
        got.themes == ["police"] and got.movie == "Film" and got.names == ["Ravi"]
    )  # "teaser" is on the avoid list


def test_without_a_model_a_record_with_no_saved_answer_gets_no_theme() -> None:
    out = run(
        [record("N-A", "unseen text for this test")],
        {"use_agent": False, "use_cache": False},
    )
    assert out.records[0].themes == [] and "0 of 1" in out.summary
