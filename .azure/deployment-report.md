# Gradient Media Studio deployment report

Verified 9 December 2026. App: **http://20.127.102.236/**. PostgreSQL migration, live GPT integration, backup restoration and VM reboot passed. Detailed counts, hashes and transaction checks: [PostgreSQL migration report](postgresql-migration-report.md). UI evidence: [Playwright verification](playwright-verification.md).

## Infrastructure and access

Subscription dcc2aac6-e6ba-4f21-92aa-16ce37e462d8; resource group rg-hack-prism. VM gradient-sample-vm remains in East US: Ubuntu 24.04, Standard_B2as_v2, 2 vCPU/8 GiB, 30 GiB Standard SSD OS and 32 GiB persistent data disk. No duplicate VM, Redis, HA or replica was added.

Managed PostgreSQL gradient-sample-pg-7nh5lh is Ready in East US 2: PostgreSQL 16, Standard_B1ms (1 vCPU/2 GiB), **32 GiB Premium SSD P4**, auto-growth Disabled, seven-day LRS backups, no HA. East US was restricted; actual East US 2 deployment succeeded after validation. Public DB access is Disabled. Dedicated subnet/VNet, bidirectional global peering and private DNS connect the VM; 5432 admits only the VM /32 and DB subnet. Actual connection used private DB_PRIVATE_ADDRESS, verify-full and TLS 1.3; observed SELECT round-trip median 5.7–5.8 ms.

HTTP/SSH are source-IP-restricted public endpoints. The requested VPN /32 was added to NSG, Nginx and Key Vault, alongside the previous operator /32 to prevent lockout. Exact operator addresses live in ignored local configuration. VPN egress was not active at the check, so rule creation is verified but VPN connectivity is not. There is no Azure VPN gateway or proven private client route. PostgreSQL remains private; local access uses an SSH forward.

## Data and runtime proof

Actual preserved SQLite: objects (7 columns, 13 rows), events (4 columns, 141 rows), plus internal sqlite_sequence (2 columns, 1 row). Thus **two application tables, 11 application columns**. All 13 objects and 141 events copied exactly, including raw JSON text, IDs, timestamps and event sequence. Complete source/target row hashes matched. Source SQLite and compatible backup/release remain intact. Disk data/snapshots/results/outbox retain their paths.

The real Psycopg adapter serializes metadata transactions and reuses nested reads. API and subprocess worker use it; missing PG credentials fail startup rather than falling back. Health runs a database query. The running API identified gradient_media/gradient_app. A browser-created draft and new worker events exist in PG and not SQLite; SQLite source hash remained unchanged. App role has DML/sequence access but no admin, database/role creation or schema CREATE.

Eight-way admission allowed exactly one job; rollback, JSON semantics, revision conflicts, event cursors and nested transactions passed. Isolated real API/worker checks covered busy409, request idempotence, author403, distinct approver, duplicate emission, rejected no-write and logout401. Post-cutover PG+GPT worker completed with 25 live model calls and 1,500 rights/9 channels/528 slots.

## Model and credentials

Deployment gradient-gpt-6-1-sol: gpt-6.1-sol version2026-09-29, GlobalStandard10 units, Succeeded, configured 10,000 TPM/10 RPM, Microsoft.DefaultV2, NoAutoUpgrade. Existing DeepSeek unchanged. Existing Azure Responses adapter enabled; $0.50/run soft budget, 60s timeout, estimated $2/$10 per million input/output tokens. The pre-call budget is not an Azure billing cap.

Structured probe: 198 input/30 output tokens, $0.000696. Pre-migration Media run: 24 calls, $0.051918. Post-migration run: 25 calls, 21,578 input/1,383 output tokens, $0.056986. Total recorded integration estimate $0.109600. Calls occurred in uncertain-clause review; deterministic classification/parsing and safe retention remain. These are integration checks, not a model-accuracy benchmark or external launch.

Key Vault kvgrad7nh5lhizclxlm separates AI app, DB app, DB admin, VM SSH admin and isolated local app credentials. VM identity reads only the named AI/DB app secrets. Actual reads of both administrator secrets returned403, also after reboot. No passwords/keys in Git, argv or reports. Ignored local .env has a user-only ACL and only local-role/approved AI credentials; local model use defaults OFF.

## Recovery, monitoring and software

Current PG custom dump plus matching files restored into a separate drill database: **1,297 files**, 18 objects/207 events and complete logical hash matched. Managed PG's first automatic Full backup completed 16:18:30 UTC. Managed-server PITR was not tested. Seven successful PG custom copies are retained; SQLite rollback copies are preserved.

Actual VM reboot preserved PG rows/hash/sequence, original SQLite physical hash and 32 artifact-file aggregate. API/Nginx and backup/health timers resumed active. Earlier Azure VM backup job completed 14:14:37 UTC with a valid filesystem-consistent recovery point; full Azure VM restore was not tested. Existing workspace/AMA/DCR ingested heartbeat, CPU, memory and disk. Notifications have no recipients.

VM software: Git2.43, Node24.24/npm11.21, Python3.12.3, uv0.12.9, FastAPI0.166, Pydantic2.14, OpenAI3.63, Psycopg3.3.10. Linux npm ci/build and native dependency restore passed. The Git deploy helper preserves both PG/OpenAI extras, refuses old SQLite-only revisions/active jobs, backs up the active backend and preserves shared data.

## Git, local setup and costs

Local persistence files matched the VM serving overlay byte-for-byte before publication. The VM maintenance checkout was still clean at base3173729, separate from the deployed copy. User authorized GitHub publication, local/VM fast-forward sync and guarded deployment. Final identities and push/pull results are recorded in ignored Git-sync evidence. Only GitHub spoc is used; Bitbucket origin stays configured without writes.

The native local clone is complete: PostgreSQL17.9 on localhost15433, same database name gradient_media, isolated local role and files. Exact25objects/207events and1,297files matched before explicit local path rebinding. Local API/worker/approval/idempotency checks passed with0model calls; cloned history/evidence reads passed. The local app works without SSH/VPN; old task-owned DB forwarding was stopped. Existing user services remain intact. See local-clone-report.md. Root postgresql_schema.sql is the actual portable production schema-only export, verified in a fresh local database.

Running retail baseline: VM compute about $54.90/730h; PG compute plus32GiB storage about $16.09/730h. Combined $70.99/month excludes VM disks/IP, DNS, cross-region peering, backup overage, logs, tax and inference. Resources remain running; these estimates are not bills/caps.

Restricted HTTP demo identity and single-VM workers remain. Legacy /console expects an excluded evaluator-era API and shows404; it was not exposed. Switching an already-open saved Media deep link may need one refresh. API-created test drafts can show Unsaved from browser default setup; they were not overwritten. No unrelated UI/business features were added.

## PostgreSQL direct VPN access - 10 December 2026

The existing server was converted in place from VNet integration to Private Link-capable networking after explicit user approval. No database or original resource was deleted/recreated. Public access is enabled with exactly one firewall rule whose start/end are the approved VPN egress IPv4 (recorded only in ignored operator configuration). There is no all-address or AllowAllAzureIps rule. The VM uses a new approved private endpoint and private DNS in its existing app VNet; only the VM private address is allowed through its endpoint subnet NSG.

The local machine connected directly to the unchanged Azure hostname on5432, without SSH, using the existing gradient_app credential from Key Vault. The observed database client address matched the VPN egress; verify-full and TLS1.3 passed. The VM independently resolved the same hostname privately and its PostgreSQL/API health passed after service restart. API, Nginx, health timer and backup timer are active again.

A consistent custom dump and1297matchingfiles were taken before conversion at /srv/gradient/backups/20261210T053233Z-postgres. Before/after29objects and207events had the exact same SHA25631c3be407d551256eaa3ed6bc232f8c1a4399a2d68cb66f2b5ae1635178c71b9. Existing table structure, database name, hostname and credentials were preserved. The native local clone and its .env remain separate and unchanged. PG16/B1ms/32GiB/noHA/seven-day backup sizing remains; the private endpoint incurs an additional Private Link charge.

Infrastructure now includes infra/postgres-access.bicep; infra/postgres.bicep preserves the approved dual-access network mode and exact-IP rule. Raw validation, what-if, backup/hash and direct connection evidence lives under ignored .azure/artifacts/postgres-network-* and postgres-public-verification.json. The conversion is irreversible; never reapply the old delegated-subnet server definition.
