from __future__ import annotations

from pathlib import Path

import pytest

from tests.helpers import indian_archive


@pytest.fixture(scope="session")
def base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A small Indian archive (India is its only territory), built once for the whole test run."""
    return indian_archive(tmp_path_factory.mktemp("archive") / "out")
