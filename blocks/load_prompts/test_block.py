from __future__ import annotations

import pytest

from contract.block import make_context

from .block import EVERY, PROMPTS, LoadPrompts, LoadPromptsInput, LoadPromptsOutput


def run(settings: dict[str, object] | None = None) -> LoadPromptsOutput:
    return (
        LoadPrompts()
        .run(LoadPromptsInput(), make_context(settings=settings or {}))
        .output
    )


def test_every_prompt_of_the_pipelines_is_a_file_in_the_prompts_folder() -> None:
    assert all((PROMPTS / f"{n}.md").is_file() for n in EVERY)
    out = run()
    assert set(out.prompts) == set(EVERY) and all(out.prompts.values())
    assert out.placeholders["schedule_day_agent"] == ["brief"] and out.placeholders[
        "theme_filter_agent"
    ] == ["categories"]


def test_a_run_may_use_its_own_text_without_changing_the_file() -> None:
    before = (PROMPTS / "ad_planner_agent.md").read_text(encoding="utf-8")
    out = run(
        {
            "names": ["ad_planner_agent"],
            "overrides": {"ad_planner_agent": " My own instructions. "},
        }
    )
    assert (
        out.prompts == {"ad_planner_agent": "My own instructions."}
        and "overridden" in out.summary
    )
    assert (PROMPTS / "ad_planner_agent.md").read_text(encoding="utf-8") == before


def test_an_unknown_file_a_path_in_a_name_or_an_override_for_an_unloaded_prompt_is_refused() -> (
    None
):
    with pytest.raises(FileNotFoundError):
        run({"names": ["nope"]})
    with pytest.raises(ValueError):
        run({"names": ["../x"]})
    with pytest.raises(ValueError):
        run({"names": ["ad_planner_agent"], "overrides": {"event_theme_agent": "x"}})
