"""data/build_db.py: the dataset loads into DuckDB and the weekly tables keep only N weeks."""

import importlib.util
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "build_db", ROOT / "data" / "build_db.py"
)
assert _spec is not None and _spec.loader is not None
build_db = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_db)


@pytest.fixture(scope="module")
def dataset(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("gen") / "out"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "data" / "generate.py"),
            "--seed",
            "7",
            "--out",
            str(out),
        ],
        check=True,
        capture_output=True,
    )
    return out


def test_weeks_kept_counts_back_from_the_latest_monday() -> None:
    weeks = build_db.weeks_kept(date(2026, 2, 4), 3)  # a Wednesday
    assert weeks == {"2026-02-02", "2026-01-26", "2026-01-19"}


def test_weekly_tables_keep_23_weeks_and_the_rest_is_whole(
    dataset: Path, tmp_path: Path
) -> None:
    db = tmp_path / "t.duckdb"
    counts = build_db.build(dataset, db, 23)
    con = duckdb.connect(str(db), read_only=True)
    for table in build_db.WEEKLY:
        (n_weeks,) = con.execute(
            f"SELECT COUNT(DISTINCT week) FROM {table}"
        ).fetchall()[0]
        assert n_weeks == 23
    (first, last) = con.execute(
        "SELECT MIN(week), MAX(week) FROM trends_weekly"
    ).fetchall()[0]
    assert date.fromisoformat(last) - date.fromisoformat(first) == timedelta(weeks=22)
    (n_titles,) = con.execute("SELECT COUNT(*) FROM titles").fetchall()[0]
    assert n_titles == counts["titles"] > 1000
    (with_text,) = con.execute(
        "SELECT COUNT(*) FROM contracts WHERE text LIKE '%Schedule A%'"
    ).fetchall()[0]
    assert with_text == counts["contracts"]
    meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
    assert meta["weeks_kept"] == "23"
    con.close()


def test_rebuild_replaces_the_file_and_leaves_no_temp_file(
    dataset: Path, tmp_path: Path
) -> None:
    db = tmp_path / "t.duckdb"
    build_db.build(dataset, db, 5)
    build_db.build(dataset, db, 8)
    con = duckdb.connect(str(db), read_only=True)
    (n,) = con.execute("SELECT COUNT(DISTINCT week) FROM trends_weekly").fetchall()[0]
    assert n == 8
    con.close()
    assert not list(tmp_path.glob("*.building"))


def test_refuses_the_answer_key_folder(dataset: Path, tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        build_db.build(dataset / "_key", tmp_path / "k.db", 23)
