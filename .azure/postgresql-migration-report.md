# PostgreSQL migration — verified deployment record

9 December 2026. Target subscription `dcc2aac6-e6ba-4f21-92aa-16ce37e462d8`, resource group `rg-hack-prism`. Current source data was copied from the deployed VM, with application writers stopped. The original SQLite file and compatible release/backups were retained.

## Managed database and private connection

- Server `gradient-sample-pg-7nh5lh`, PostgreSQL16, **East US 2**, Burstable **Standard_B1ms (1 vCPU/2 GiB)**, **32 GiB Premium SSD**, auto-growth **Disabled**, seven-day local backup retention, HA disabled; no replicas. The VM remains East US,2vCPU/8GiB,30GiB OS/32GiB data.
- East US capability API explicitly reported provisioning restricted. East US 2 was unrestricted and advertised B1ms/PostgreSQL16/32GiB. Bicep compilation and ARM validation passed; what-if Create9/Ignore17, no Modify/Delete. The actual deployment subsequently Succeeded and server Ready. Catalog availability was not used as a substitute for deployment proof.
- DB VNet `gradient-postgres-vnet`DB_VNET_CIDR, delegated subnetDB_SUBNET_CIDR. Both directions of global peering connect the existing East US app VNet. Private DNS zone `gradient.private.postgres.database.azure.com` is linked to both VNets. Database NSG permits5432 only from VMVM_PRIVATE_CIDR and its own delegated subnet; other inbound denied. Public network access Disabled.
- VM resolution and actual database identity returned privateDB_PRIVATE_ADDRESS. Connection used **sslmode=verify-full**, trusted system CA, **TLS1.3**. Ten SELECT1 round trips had median5.731ms in the pre-cutover check; this is a sample observation, not a latency guarantee.

## Exact migration baseline

Two application tables, `objects` and `events`, were migrated. JSON remains raw **TEXT**, including original whitespace, number/string/null semantics; epoch values use DOUBLE PRECISION, revisions/event sequence BIGINT. Existing primary keys and both lookup indexes are preserved. No new business tables or normalized entity redesign were introduced.

| Object kind | SQLite at cutover | PostgreSQL at cutover |
|---|---:|---:|
| dataset |2|2|
| emission |1|1|
| job |2|2|
| proposal |2|2|
| session |3|3|
| spec |3|3|
| **objects total** |**13**|**13**|
| **events** |**141**|**141**|

Complete ordered row-value SHA256 on both sides: `88cf7bc4ad9f2d5880fbbf4200c40e895c7a466464329cbd2ebcf7dd51b83ce7`. This includes every ID, owner, revision, state, raw body and timestamp, plus every event sequence/job/body/time. The PostgreSQL event sequence was set to141 so the next event is142. The original SQLite sequence was considered even if it exceeded the maximum surviving row. Migration required an empty target and rolled back on any mismatch.

Only one current backend SQLite store was found under serving runs: `/srv/gradient/runs/media-studio/studio.sqlite3`. Historical copies in backups remain rollback evidence. Public datasets, frozen snapshots, job results and outbox files stay on `/srv/gradient`; metadata migration does not replace them.

## Code and runtime routing

The approved persistence change modifies `demo/media_api/repository.py`, the database health query in `app.py`, and the PostgreSQL dependency in `pyproject.toml`/`uv.lock`. Business blocks, protected contract and session/approval logic are unchanged. Psycopg3.3.10 and OpenAI3.63.0 are installed in the Linux release.

The API and subprocess worker both use Repository. PostgreSQL transactions use a transaction-scoped advisory lock for the existing read/check/write invariants. Nested repository reads reuse the outer transaction through ContextVar; exceptions roll back. Existing static SQL placeholders are adapted, BEGIN IMMEDIATE maps to the already-held transaction lock, and mapping/positional row access is preserved. A configured PostgreSQL backend with a missing secret **fails startup**, with no SQLite fallback. Health executes an actual database query and reports `database=postgresql`.

`MEDIA_DATABASE_PROVIDER=postgresql` selects a named-secret bootstrap which loads `MEDIA_DATABASE_URL` into a600-permission memory-backed file under `/run/gradient`; persistent app.env contains no password/URL credential. Child workers inherit this environment. The running API's selected non-secret flags and credential-presence booleans were verified. A browser-created routing-verification draft exists in PostgreSQL and is absent from SQLite; the full post-cutover worker run and its ordered events also exist in PostgreSQL. Original SQLite logical state remains exactly equal to the cutover source after these writes.

## Credentials and least privilege

Vault `kvgrad7nh5lhizclxlm`: `gradient-postgres-admin` stores the separate administrator credential, and `gradient-postgres-app` stores the least-privilege application URL. Passwords were generated in memory and transported only through HTTPS/Key Vault and encrypted SSH stdin; none appear in argv, repository, reports or output. The app role `gradient_app` has database CONNECT, schema USAGE, table SELECT/INSERT/UPDATE/DELETE and sequence USAGE/SELECT; no superuser, database/role creation or schema CREATE. A separate `gradient_verify` database isolates tests.

VM managed identity has Secrets User only on the individual DB-app and AI-app secrets. Operator write/read grants are limited to individual named secrets. Actual VM requests to both `gradient-postgres-admin` and `gradient-sample-vm-ssh-private-key` returned403. No vault-wide app reader was restored. The existing AI secret/deployment was retained.

## Acceptance evidence

- Real PostgreSQL tests: exact JSON values, nested transactions, rollback,8 parallel admissions with exactly1 accepted, conflicting edits with1 save/1 conflict, event cursor and app-role permission checks passed.
- Real isolated API+subprocess workflow:1,500 rights,9 channels,528 slots,1,480 titles; no model calls. Run-request idempotence, busy-worker409, author approval403, different approver, duplicate emission equality, rejected-proposal no-write, logout401, optimistic revision409 and75 ordered events passed. Test artifacts are local only; no external publication occurred.
- Direct VM-IP browser kept its pre-migration session and loaded UI; health/session/datasets/specs/runs/proposals all returned200 against PostgreSQL. This confirms the existing cookie/session survived rather than requiring a fresh sign-in.
- Post-cutover actual PostgreSQL+GPT worker run `7a7becb857599c064621b166` completed:25 model calls, estimated$0.056986, runtime108.331s observed /105.06s recorded;1,500 rights,9 channels,528 slots. This is a bounded integration check, not human rights review or model accuracy benchmarking. Genre classification and ordinary contract parsing retained their existing deterministic paths; model calls were in uncertain-clause review. Safe retention/fallback remains part of the app.
- Initial standalone adapter probe:198 input/30 output tokens,$0.000696. Earlier pre-migration Media model run:24 calls,19,724 input/1,247 output,$0.051918. Total recorded integration estimate across these three checks:$0.109600. App budget$0.50/run is a pre-call soft budget, not an Azure billing cap; a final call/retries can differ from recorded estimates.

## Backup, rollback and operations

Final pre-cutover SQLite+artifact backup: `/srv/gradient/backups/20261209T161739Z`,1,285 files. The original SQLite file remains intact. PostgreSQL backups use a quiesced custom pg_dump plus matching files and hashes, keeping seven successful PG copies; SQLite rollback copies are preserved. Backup uses only the app credential, while restore drills obtain the administrator credential through the operator's encrypted stdin bridge. Managed PostgreSQL's first automatic Full backup was observed completed at16:18:30UTC /21:48:30IST. A full Azure-managed-server PITR drill is separate from the custom-dump restore check.

The rollback record `/srv/gradient/runs/model-integration/sqlite-rollback.json` identifies the exact previous API/frontend release and `/etc/gradient/app.env.before-postgres`. A rollback after new PostgreSQL writes requires reconciling those writes; simply pointing back at the older SQLite snapshot would lose them. Do not switch links during jobs or overwrite the original database.

The Git deployment helper restores both locked OpenAI and PostgreSQL extras, checks the active PostgreSQL database for busy jobs, takes the correct backend backup and refuses an older Git revision without PostgreSQL support. The reviewed persistence and hosting changes are delivered together on media-updates through GitHub spoc, followed by fast-forward checkout sync and guarded deployment. Final commit identities and source-byte comparison are recorded in ignored Git-sync evidence. An older revision without PostgreSQL support is refused.

The application remains restricted single-VM HTTP demo hosting at **http://20.127.102.236/**, approved operator/VPN /32 allowlist. Retail database estimate:$0.017/hour×730+$0.115/GB-month×32≈**$16.09/month**, excluding private DNS, cross-region peering traffic, excess backup usage/tax. VM compute remains about$54.90/730h plus existing disks/IP/monitoring/backup; model inference is additional pay-as-you-go. Resources remain allocated/running. No HA, public production identity, HTTPS domain or notification recipients were added.

Final measured table/column inventory, post-write counts, hashes and restart/restore evidence are appended below once collected.

## Final measured inventory and recovery checks

Actual preserved SQLite PRAGMA inventory: objects has7columns(kind,id,owner,revision,state,body,updated),13rows; events has4columns(seq,job,at,body),141rows. Thus2applicationtables and11applicationcolumns. Internal sqlite_sequence has2columns(name,seq),1row; counting internal metadata gives3physicaltables/13columnslots, not3applicationentities. PostgreSQL production has the same11applicationcolumns with TEXT/BIGINT/DOUBLE PRECISION mapping as described above.

After the new worker, session and browser draft checks, current PostgreSQL contained18objects: dataset3,emission1,job3,proposal2,session4,spec5;207events,maximum/sequence207,next expected208. The increase over13/141 is actual post-cutover test activity. Current PostgreSQL logical hash c21d395d790bafb4f1b26257791e8ebe6bf20d87d3cd6548994172b7791264e9. Browser-created draft fe57648f9223be5e057abea6 exists in PostgreSQL and not SQLite; new worker7a7becb857599c064621b166 has66 PostgreSQL events and25recorded model calls. SQLite logical source hash still exactly matches88cf7... baseline. SQLite physical hash404ad1b12d392a68a6781df74d77765a4830ed09e77b70fa0c863491eccaa609.

Current backup /srv/gradient/backups/20261209T162433Z-postgres restored into separate database gradient_restore_1796833584. All1,297manifest files verified; restored18objects/207events and complete logical hash matched exactly. Production database was not overwritten. PostgreSQL-managed automatic Full backup completed16:18:30UTC was independently listed.

Actual VM reboot passed after migration: API,Nginx,backup timer andhealth timer allactive; PostgreSQL row/hash/sequence,SQLite physical hash and32retained artifact files/hash remained identical. Artifact aggregate c2bf4ddf7f409273f1fafadf3e4256f4792b2b2d126f9449d65e4ab5312be5a7. Both admin-secret requests remained403 after reboot. API health still databasepostgresql/modelconfigured-adapter. The active API release is /opt/gradient/releases/postgres-e8c125dfdbdc; the frontend retains the verified Linux build at /opt/gradient/releases/3173729205afc688cca0d6961689f7fe645b0985/frontend/roizor-studio.
