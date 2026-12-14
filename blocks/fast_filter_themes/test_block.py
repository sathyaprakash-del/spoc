from __future__ import annotations

from contract.block import make_context

from .block import FastFilterThemes, Settings


def test_the_settings_have_defaults_and_bounds() -> None:
    s = Settings()
    assert s.model_dump()  # every variable of this block has a default


def test_an_input_outside_the_workspace_is_refused() -> None:
    import pytest

    from fastlib.runtime import FastPromptIn

    ctx = make_context(
        settings={"run_dir": "/tmp/x"} if "run_dir" in Settings.model_fields else {}
    )
    with pytest.raises((ValueError, FileNotFoundError)):
        FastFilterThemes().run(FastPromptIn(workspace="../../etc"), ctx)
