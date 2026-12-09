"""SQLite or PostgreSQL persistence, one transaction per request/worker operation.

PostgreSQL deliberately serializes these small metadata transactions with one
transaction-scoped advisory lock. This preserves the existing BEGIN IMMEDIATE
read/check/write invariants, including admission and emission idempotency.
"""

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path


class _Row(dict):
    def __getitem__(self, key):
        return tuple(self.values())[key] if isinstance(key, int) else super().__getitem__(key)


class _Cursor:
    def __init__(self, cursor):
        self.cursor = cursor

    def fetchone(self):
        row = self.cursor.fetchone()
        return None if row is None else _Row(row)

    def fetchall(self):
        return [_Row(row) for row in self.cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class _Postgres:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, parameters=()):
        if sql.strip().upper() == "BEGIN IMMEDIATE":
            # The context already holds the same lock for every metadata transaction.
            return None
        # All statements are internal static SQL; no user-provided SQL is accepted.
        return _Cursor(self.connection.execute(sql.replace("?", "%s"), parameters))


class Repository:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "studio.sqlite3"
        self.database_url = os.environ.get("MEDIA_DATABASE_URL", "").strip()
        if os.environ.get("MEDIA_DATABASE_PROVIDER") == "postgresql" and not self.database_url:
            raise RuntimeError("PostgreSQL is configured but its credential is missing; refusing SQLite fallback")
        self.backend = "postgresql" if self.database_url else "sqlite"
        self._transaction = ContextVar("media_metadata_transaction", default=None)
        if self.database_url:
            if not self.database_url.startswith(("postgresql://", "postgres://", "host=")):
                raise ValueError("MEDIA_DATABASE_URL must be PostgreSQL; refusing fallback")
            with self.db() as db:
                # Provisioning/migration owns DDL. The application has only DML grants.
                db.execute("SELECT kind,id FROM objects LIMIT 0")
                db.execute("SELECT seq FROM events LIMIT 0")
            return
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS objects (
                    kind TEXT, id TEXT, owner TEXT, revision INTEGER DEFAULT 1,
                    state TEXT, body TEXT, updated REAL,
                    PRIMARY KEY(kind,id));
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT, at REAL, body TEXT);
                CREATE INDEX IF NOT EXISTS object_owner ON objects(kind,owner);
                CREATE INDEX IF NOT EXISTS job_events ON events(job,seq);
            """)

    @contextmanager
    def db(self):
        if self.database_url:
            import psycopg
            from psycopg.rows import dict_row

            current = self._transaction.get()
            if current is not None:
                # Approval helpers can read through the same repository while an
                # outer transaction holds the lock. Reuse its snapshot/connection.
                yield current
                return
            with psycopg.connect(self.database_url, row_factory=dict_row, connect_timeout=10,
                                 application_name="gradient-media") as connection:
                connection.execute("SET LOCAL lock_timeout = '20s'")
                connection.execute("SET LOCAL statement_timeout = '30s'")
                connection.execute("SELECT pg_advisory_xact_lock(724701614283)")
                state = self._transaction.set(_Postgres(connection))
                try:
                    yield self._transaction.get()
                finally:
                    self._transaction.reset(state)
            return
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=20000")
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def decode(row):
        return None if row is None else {**dict(row), "body": json.loads(row["body"])}

    def get(self, kind, ident, db=None):
        if db is not None:
            return self.decode(
                db.execute(
                    "SELECT * FROM objects WHERE kind=? AND id=?", (kind, ident)
                ).fetchone()
            )
        with self.db() as conn:
            return self.get(kind, ident, conn)

    def put(self, kind, ident, owner, state, body, revision=1, db=None):
        if db is None:
            with self.db() as conn:
                return self.put(kind, ident, owner, state, body, revision, conn)
        db.execute(
            "INSERT INTO objects VALUES(?,?,?,?,?,?,?) ON CONFLICT(kind,id) DO UPDATE SET owner=excluded.owner,revision=excluded.revision,state=excluded.state,body=excluded.body,updated=excluded.updated",
            (
                kind,
                ident,
                owner,
                revision,
                state,
                json.dumps(body, default=str),
                time.time(),
            ),
        )
        return self.get(kind, ident, db)

    def list(self, kind, owner=None):
        with self.db() as db:
            rows = db.execute(
                "SELECT * FROM objects WHERE kind=?"
                + (" AND owner=?" if owner else "")
                + " ORDER BY updated DESC",
                (kind, owner) if owner else (kind,),
            ).fetchall()
            return [self.decode(row) for row in rows]

    def event(self, job, payload):
        with self.db() as db:
            db.execute(
                "INSERT INTO events(job,at,body) VALUES(?,?,?)",
                (job, time.time(), json.dumps(payload, default=str)),
            )

    def events(self, job, after=0):
        with self.db() as db:
            return [
                {**dict(row), "body": json.loads(row["body"])}
                for row in db.execute(
                    "SELECT * FROM events WHERE job=? AND seq>? ORDER BY seq LIMIT 500",
                    (job, after),
                )
            ]
