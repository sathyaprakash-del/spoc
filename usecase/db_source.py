"""Use a DuckDB database (data/out/live/spoc.duckdb, made by `make db`) as a use case's data source.

The store only loads a data folder, so the runner exports the database to a temporary folder
of Parquet files and contract documents and loads that: blocks see exactly what they would see from
a CSV dataset, and the store still locks file access after loading. The contract is untouched.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb


def is_db(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in (".duckdb", ".ddb")


def _connect(db: Path) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db.resolve()), read_only=True)


def export_db(db: Path, folder: Path) -> list[str]:
    """Write every table of `db` to `folder`/<table>.parquet, contract text to contracts/<id>.md
    and the stored meta.json. Returns the table names written."""
    con = _connect(db)
    try:
        meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
        if "meta_json" not in meta:
            raise ValueError(f"{db} has no meta_json: rebuild it with `make db`")
        (folder / "meta.json").write_text(meta["meta_json"], encoding="utf-8")
        tables = [
            str(r[0])
            for r in con.execute(
                "SELECT table_name FROM duckdb_tables() WHERE table_name <> 'meta' "
                "ORDER BY table_name"
            ).fetchall()
        ]
        for table in tables:
            columns = [
                str(r[0])
                for r in con.execute(
                    "SELECT column_name FROM duckdb_columns() WHERE table_name = ? "
                    "ORDER BY column_index",
                    [table],
                ).fetchall()
                if not (table == "contracts" and r[0] == "text")
            ]
            select = ", ".join(f'"{c}"' for c in columns)
            target = str(folder / f"{table}.parquet").replace("'", "''")
            con.execute(
                f"COPY (SELECT {select} FROM \"{table}\") TO '{target}' (FORMAT parquet)"
            )
        if "contracts" in tables:
            (folder / "contracts").mkdir(exist_ok=True)
            for cid, text in con.execute(
                "SELECT contract_id, text FROM contracts"
            ).fetchall():
                (folder / "contracts" / f"{cid}.md").write_text(
                    str(text or ""), encoding="utf-8"
                )
        return tables
    finally:
        con.close()


def meta_of(db: Path) -> dict[str, object]:
    con = _connect(db)
    try:
        raw = dict(con.execute("SELECT key, value FROM meta").fetchall())
    finally:
        con.close()
    loaded = json.loads(raw.get("meta_json", "{}"))
    return dict(loaded) if isinstance(loaded, dict) else {}
