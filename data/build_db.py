"""Load a public dataset folder into one DuckDB file.

    make db                                  # data/out -> data/out/live/spoc.duckdb, last 23 weeks
    uv run python data/build_db.py --data-dir data/out --out data/out/live/spoc.duckdb --weeks 23

The weekly tables (trends_weekly, ad_demand_weekly) keep only the latest N weeks, counted back from
the latest Monday on or before meta.json's as_of_date. Every other table is loaded whole. Contract
text goes in as a column of `contracts`, so the whole archive can be queried from one place.

Only public files are read: never `_key/`. The file is built beside the target and renamed into
place, so a failed build leaves the old database untouched.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb

# table -> (columns with DuckDB types, primary key). Column order matches the public CSV headers.
TABLES: dict[str, tuple[dict[str, str], list[str]]] = {
    "titles": (
        {
            "title_id": "VARCHAR", "series_id": "VARCHAR", "episode_no": "INTEGER", "kind": "VARCHAR",
            "year": "INTEGER", "genre": "VARCHAR", "cast": "VARCHAR", "duration_min": "INTEGER",
            "synopsis": "VARCHAR", "storage_tier": "VARCHAR",
        },
        ["title_id"],
    ),
    "contracts": (
        {"contract_id": "VARCHAR", "rights_holder": "VARCHAR", "file": "VARCHAR", "amends": "VARCHAR"},
        ["contract_id"],
    ),
    "title_contracts": ({"title_id": "VARCHAR", "contract_id": "VARCHAR"}, ["title_id", "contract_id"]),
    "territories": ({"territory_code": "VARCHAR", "region": "VARCHAR"}, ["territory_code"]),
    "rights_queue": ({"title_id": "VARCHAR", "territory": "VARCHAR"}, ["title_id", "territory"]),
    "viewing_monthly": (
        {
            "title_id": "VARCHAR", "genre": "VARCHAR", "territory": "VARCHAR", "month": "VARCHAR",
            "viewing_hours": "DOUBLE",
        },
        ["title_id", "territory", "month"],
    ),
    "topics": (
        {
            "topic": "VARCHAR", "genre": "VARCHAR", "year_from": "INTEGER", "year_to": "INTEGER",
            "cast_member": "VARCHAR",
        },
        ["topic"],
    ),
    "trends_weekly": (
        {"topic": "VARCHAR", "territory": "VARCHAR", "week": "VARCHAR", "search_interest": "INTEGER"},
        ["topic", "territory", "week"],
    ),
    "events": (
        {
            "event_id": "VARCHAR", "date": "VARCHAR", "territory": "VARCHAR", "kind": "VARCHAR",
            "description": "VARCHAR", "related_topic": "VARCHAR",
        },
        ["event_id"],
    ),
    "ad_demand_weekly": (
        {"genre": "VARCHAR", "territory": "VARCHAR", "week": "VARCHAR", "fill_rate": "DOUBLE", "cpm": "DOUBLE"},
        ["genre", "territory", "week"],
    ),
    "costs": ({"key": "VARCHAR", "value": "DOUBLE"}, ["key"]),
}  # fmt: skip

WEEKLY = ("trends_weekly", "ad_demand_weekly")

INDEXES = [
    "CREATE INDEX idx_titles_series ON titles(series_id, episode_no)",
    "CREATE INDEX idx_titles_genre_year ON titles(genre, year)",
    "CREATE INDEX idx_viewing_genre ON viewing_monthly(genre, territory)",
    "CREATE INDEX idx_trends_week ON trends_weekly(territory, week)",
]


def weeks_kept(as_of: date, n: int) -> set[str]:
    """The n Mondays ending with the latest Monday on or before `as_of`."""
    latest = as_of - timedelta(days=as_of.weekday())
    return {(latest - timedelta(weeks=k)).isoformat() for k in range(n)}


def _keep_live_tables(con: duckdb.DuckDBPyConnection, old: Path) -> None:
    """Copy the scout's tables from the database being replaced, so `make db` never loses them."""
    from scout.db import LIVE_TABLES, ensure_tables

    ensure_tables(con)
    if not old.is_file():
        return
    con.execute("ATTACH ? AS old (READ_ONLY)", [str(old.resolve())])
    try:
        have = {
            r[0]
            for r in con.execute(
                "SELECT table_name FROM duckdb_tables() WHERE database_name = 'old'"
            ).fetchall()
        }
        for name in LIVE_TABLES:
            if name in have:
                con.execute(f'INSERT INTO main."{name}" SELECT * FROM old."{name}"')
    finally:
        con.execute("DETACH old")


def build(data_dir: Path, out: Path, weeks: int) -> dict[str, int]:
    if "_key" in data_dir.resolve().parts:
        raise SystemExit("Refusing to read the answer key folder")
    meta = json.loads((data_dir / "meta.json").read_text(encoding="utf-8"))
    as_of = date.fromisoformat(meta["as_of_date"])
    keep = sorted(weeks_kept(as_of, weeks))

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".building")
    tmp.unlink(missing_ok=True)
    counts: dict[str, int] = {}
    con = duckdb.connect(str(tmp))
    try:
        for name, (columns, key) in TABLES.items():
            defs = ", ".join(f'"{c}" {t}' for c, t in columns.items())
            extra = ', "text" VARCHAR' if name == "contracts" else ""
            pk = ", ".join(f'"{c}"' for c in key)
            con.execute(f'CREATE TABLE "{name}" ({defs}{extra}, PRIMARY KEY ({pk}))')
            casts = ", ".join(
                f'CAST(NULLIF("{c}", \'\') AS {t}) AS "{c}"' for c, t in columns.items()
            )
            source = f"read_csv('{data_dir / (name + '.csv')}', header = true, all_varchar = true)"
            where = ""
            params: list[object] = []
            if name in WEEKLY:
                where = " WHERE week IN (SELECT UNNEST(?::VARCHAR[]))"
                params = [keep]
            cols = ", ".join(f'"{c}"' for c in columns)
            con.execute(
                f'INSERT INTO "{name}" ({cols}) SELECT {casts} FROM {source}{where}',
                params,
            )
            if name == "contracts":
                rows = con.execute("SELECT contract_id, file FROM contracts").fetchall()
                con.executemany(
                    "UPDATE contracts SET text = ? WHERE contract_id = ?",
                    [
                        ((data_dir / f).read_text(encoding="utf-8"), cid)
                        for cid, f in rows
                    ],
                )
            (n,) = con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone() or (0,)
            counts[name] = int(n)
        for stmt in INDEXES:
            con.execute(stmt)
        con.execute("CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
        con.executemany(
            "INSERT INTO meta VALUES (?, ?)",
            [
                ("meta_json", json.dumps(meta)),
                ("as_of_date", meta["as_of_date"]),
                ("statement", str(meta.get("statement", ""))),
                ("seed", str(meta.get("seed", ""))),
                ("weeks_kept", str(weeks)),
                ("first_week", keep[0]),
                ("last_week", keep[-1]),
                ("source_folder", str(data_dir)),
                ("built_at", datetime.now().isoformat(timespec="seconds")),
            ],
        )
        _keep_live_tables(con, out)
        con.execute("CHECKPOINT")
    except BaseException:
        con.close()
        tmp.unlink(missing_ok=True)
        raise
    con.close()
    tmp.replace(out)
    return counts


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--data-dir", type=Path, default=Path("data/out"))
    ap.add_argument("--out", type=Path, default=Path("data/out/live/spoc.duckdb"))
    ap.add_argument(
        "--weeks",
        type=int,
        default=23,
        help="weeks of weekly tables to keep (default 23)",
    )
    args = ap.parse_args()
    if args.weeks < 1:
        sys.exit("--weeks must be at least 1")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    counts = build(args.data_dir, args.out, args.weeks)
    print(f"wrote {args.out}")
    for name, n in counts.items():
        print(f"  {name:18} {n:>9,}")


if __name__ == "__main__":
    main()
