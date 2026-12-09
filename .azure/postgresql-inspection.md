# Historical persistence inspection - superseded by completed migration work

The user subsequently authorized migration. See postgresql-migration-report.md for current managed PostgreSQL implementation and live evidence. The original inspection below describes the pre-migration source.

# Backend persistence inspection — PostgreSQL deferred

Inspected 9 December 2026 from the actual serving source revision `3173729205afc688cca0d6961689f7fe645b0985`. This is an inspection, not a database migration. The latest user instruction is to inspect first and create tables afterwards. No PostgreSQL resource, DDL, schema migration or app source change was performed.

## Actual database contract

`demo/media_api/repository.py` owns the SQLite database, at `/srv/gradient/runs/media-studio/studio.sqlite3` on the persistent disk. Its two application tables are:

| Table | Existing columns and key | Existing indexes |
|---|---|---|
| `objects` | `kind TEXT`, `id TEXT`, `owner TEXT`, `revision INTEGER DEFAULT 1`, `state TEXT`, `body TEXT`, `updated REAL`; composite primary key `(kind,id)` | `object_owner(kind,owner)` |
| `events` | `seq INTEGER PRIMARY KEY AUTOINCREMENT`, `job TEXT`, `at REAL`, `body TEXT` | `job_events(job,seq)` |

SQLite may also have its internal `sqlite_sequence` table for event numbering; that is not an application entity table. The source does not declare foreign keys or strong NOT NULL constraints for these columns. A PostgreSQL design must inspect existing rows before imposing stronger constraints.

`body` stores a JSON document. The current six object kinds are logical entities in `objects`, rather than six separate SQL tables:

| Kind | ID / relationship | Stored content |
|---|---|---|
| `session` | SHA256 of the issued cookie token | email, role, expiry epoch and local-demo identity mode; the raw cookie token is not stored here |
| `dataset` | digest of owner and public-data fingerprint | canonical source path, frozen snapshot absolute path, public-file fingerprint, metadata, inventory and schema version |
| `spec` | generated ID or digest of owner/client key | title, setup, workflow, layout; revision used for optimistic editing |
| `job` | digest of owner/spec/request key | spec ID/revision, dataset ID, frozen workflow, code fingerprint, state, PID/heartbeat, result folder/hash, record counts, model calls/cost and errors |
| `proposal` | digest of spec and proposal digest | run/spec IDs, revision, frozen rights/channels/schedule snapshot, dataset/code fingerprints, expiry, approval/rejection and approver |
| `emission` | proposal ID | writing/published/failed state, digest, local outbox path and emitted-file hash receipt |

Event `seq` is ordered and used by the polling API's `after` cursor. Event `job` refers logically to a job ID; the current schema does not enforce a foreign key. The polymorphic object table means a PostgreSQL FK to `objects` needs a kind-aware design rather than an assumed simple ID-only constraint.

## What remains on disk

- `/srv/gradient/data/out`: canonical public inputs, excluding evaluator keys.
- `/srv/gradient/runs/media-studio/datasets/<fingerprint>`: immutable public snapshots.
- `/srv/gradient/runs/media-studio/jobs/<job-id>`: pipeline YAML, logs, block records, result/record/output JSON and artifacts.
- `/srv/gradient/outbox/media/<proposal-id>`: approved local launch package. The database stores its receipt and file hashes.

PostgreSQL metadata tables would not replace these files. Dataset/code fingerprints and absolute paths are validated during execution and approval. Preserve or deliberately migrate those paths and verify every referenced artifact; keeping the current managed disk is the lowest-change option.

## Minimum future PostgreSQL mapping

The closest mapping is still two tables, `objects` and `events`, with the same composite key and lookup indexes. A future adapter could use text IDs, integer/bigint revisions and event sequence, JSONB bodies, and deliberately mapped timestamps. Separate sessions/jobs/proposals tables are an optional redesign, not a requirement supported by current code.

Preserve JSON key names, nullability, number/string/boolean types, exact identifiers, owner filtering, revision conflicts and receipt idempotency. Review numeric serialization and cost/financial values rather than silently converting decimals through a different representation. The current epoch values are floating-point seconds; using PostgreSQL timestamps needs explicit UTC conversion and API compatibility.

## Application changes a migration would require

The repository directly uses `sqlite3`, `sqlite3.Row`, `?` placeholders, SQLite WAL/busy-timeout pragmas and an SQLite-style UPSERT. `app.py` and `worker.py` also execute SQL directly, including `BEGIN IMMEDIATE`, active-job counting, session deletion and multi-step approval/publication transactions. A connection-string change cannot switch this implementation to PostgreSQL.

Replace these access paths with a tested PostgreSQL adapter and transaction model. PostgreSQL row locks/advisory locks or equivalent constraints must preserve single-worker admission, request/proposal/emission idempotence, revision checks and exactly-one final approval. A default read-committed count-then-insert sequence is insufficient for the existing busy-worker invariant. Maintain event sequence/cursor semantics and recover interrupted emission states consistently.

Workers still use local subprocesses, PID/heartbeat state and local files. PostgreSQL alone does not provide a shared worker queue or multi-VM failover. Authentication remains local demo identity until a separately approved identity change.

## Recommendation and later acceptance

Keep the verified SQLite deployment for this sample while the no-app-code-change constraint remains in force. If the user next chooses PostgreSQL migration, first agree that repository/API/worker persistence changes are in scope, then prepare the managed database and adapter together. Stop writers for final cutover, copy and reconcile every object/event row and sequence, preserve path/fingerprint/receipt relationships, and exercise sessions, revision conflicts, concurrent job admission, approvals, duplicate emission, restart and backup restoration. Retain a compatible SQLite backup and release for a deliberate rollback. Table creation alone would leave the running app writing SQLite.

