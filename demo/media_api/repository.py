"""SQLite persistence, one connection per request/worker operation."""

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


class Repository:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "studio.sqlite3"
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
