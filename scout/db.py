"""The scout's tables in the DuckDB database (data/out/live/spoc.duckdb). `make db` keeps them."""

from __future__ import annotations

import duckdb

LIVE_TABLES = ("trends_live", "trend_sources", "events_live", "scout_runs")

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS trends_live (
        topic VARCHAR NOT NULL, territory VARCHAR NOT NULL, week VARCHAR NOT NULL,
        views BIGINT NOT NULL, search_interest INTEGER NOT NULL, scope VARCHAR NOT NULL,
        PRIMARY KEY (topic, territory, week))""",
    """CREATE TABLE IF NOT EXISTS trend_sources (
        topic VARCHAR NOT NULL, project VARCHAR NOT NULL, article VARCHAR NOT NULL,
        url VARCHAR NOT NULL, status VARCHAR NOT NULL, days INTEGER NOT NULL,
        fetched_at VARCHAR NOT NULL, PRIMARY KEY (topic, project, article))""",
    """CREATE TABLE IF NOT EXISTS events_live (
        event_id VARCHAR PRIMARY KEY, date VARCHAR NOT NULL, territory VARCHAR NOT NULL,
        kind VARCHAR NOT NULL, description VARCHAR NOT NULL, related_topic VARCHAR NOT NULL,
        source_url VARCHAR NOT NULL, fetched_at VARCHAR NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS scout_runs (
        run_id VARCHAR PRIMARY KEY, started_at VARCHAR NOT NULL, as_of VARCHAR NOT NULL,
        weeks INTEGER NOT NULL, topics_ok INTEGER NOT NULL, topics_failed VARCHAR NOT NULL)""",
]


def ensure_tables(con: duckdb.DuckDBPyConnection) -> None:
    for statement in SCHEMA:
        con.execute(statement)
