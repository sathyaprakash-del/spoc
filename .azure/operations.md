# Gradient operations

Current hosting uses PostgreSQL and the existing Azure GPT adapter. Detailed evidence is in deployment-report.md and postgresql-migration-report.md. No secret values belong in this document or Git.

## Hosted app and access

Open http://20.127.102.236/ from an approved operator/VPN egress /32. HTTP80 and SSH22 are source-restricted public endpoints, not a private Azure VPN. Since the approved 10 December 2026 conversion, PostgreSQL has a public endpoint restricted to the single VPN IPv4 plus a private endpoint for the VM. Nginx validates the exact VM-IP browser Origin before mapping to the unchanged localhost API protection. Backend is 127.0.0.1:8000. Email-only demo identity remains; approver programming.head@example.test must differ from author.

The requested VPN /32 is allowed in NSG, Nginx and Key Vault. Exact current addresses are in ignored .azure/network-access.local.json and Azure runtime configuration. Previous web/SSH operator access remains; PostgreSQL's public firewall independently permits only the VPN IPv4. Do not broaden PostgreSQL, SSH or web access to all addresses. A live local PostgreSQL connection verified the VPN egress with no SSH tunnel.

SSH: ssh -i "$env:USERPROFILE/.ssh/id_ed25519" gradientadmin@20.127.102.236. Verify the SSH host key against Azure first; current trusted pin is held in ignored .azure/artifacts/known_hosts.

## Git and immutable release updates

Local checkout: media-updates. GitHub remote spoc=https://github.com/sathyaprakash-del/spoc.git. Preserve Bitbucket origin, never push to it. The user authorized publication of the reviewed persistence/hosting changes; final commit/source identity proof lives under ignored .azure/artifacts.

After reviewing/committing intended changes locally, use git push spoc media-updates. On VM:

    cd /home/gradientadmin/gradient_starter_repo
    git status --short --branch
    git pull --ff-only spoc media-updates
    sudo gradient-deploy-from-git --check
    sudo gradient-deploy-from-git --deploy

A maintenance checkout pull alone does not update the running app. The helper builds a fresh immutable release, restores locked OpenAI+PostgreSQL extras and npm dependencies, builds static assets, checks schema compatibility and active PG jobs, takes a consistent backend/artifact backup, switches serving links and checks health. It refuses old revisions without PostgreSQL support. Never change serving code during an active worker; source/data fingerprints protect jobs and approvals. A rollback cannot undo new database writes or migrations.

VM paths: private maintenance checkout /home/gradientadmin/gradient_starter_repo; running /opt/gradient/current; static /opt/gradient/frontend/current; data/runs/outbox/backups under /srv/gradient. Original /srv/gradient/runs/media-studio/studio.sqlite3 remains a rollback source, not the active write database. Exact prior links/env are in /srv/gradient/runs/model-integration/sqlite-rollback.json.

## PostgreSQL, model and secret wiring

Production database gradient_media, app role gradient_app, server gradient-sample-pg-7nh5lh in EastUS2. Objects/events are the only application tables. PG16/B1ms/32GiB, auto-growthDisabled, seven-day backup, noHA. The existing server was converted in place from VNet integration to Private Link-capable networking on 10 December 2026. VM resolves the unchanged server hostname to its private endpoint on the app VNet. Public clients use the same hostname on5432 and must originate from the single approved VPN IPv4. sslmode verify-full and a trusted CA are required for both paths.

Direct local connection: host gradient-sample-pg-7nh5lh.postgres.database.azure.com, port5432, database gradient_media, user gradient_app. Use the existing gradient-postgres-app Key Vault secret; its hostname/password did not change. No SSH tunnel is needed while connected to the approved VPN. A local trusted-CA bundle for the verified Windows connection is ignored at .azure/artifacts/azure-postgres-public-ca.pem. The local development clone remains separate on localhost15433; its .env was not repointed to production.

infra/postgres.bicep now requires vpnIPv4 from the ignored operator parameters and includes infra/postgres-access.bicep. Do not restore delegatedSubnetResourceId after the irreversible conversion, and do not redeploy an older pre-conversion template. The legacy delegated subnet/peering/DNS resources remain retained; no original resource or database was deleted. The private endpoint adds an ongoing Azure Private Link charge.

The operator helper rejects wildcard/special/private VPN IPv4 values and requires a single VM /32. It recompiles the current Bicep source for every validate/what-if/deploy operation. Run it from the project root with the protected .azure/network-access.local.json and approved operator Azure login. Retired delegated-network resources are omitted from the post-conversion template and remain untouched by Incremental deployments. Before any future provisioning, run python -m scripts.azure.postgres_control validate and python -m scripts.azure.postgres_control what-if, review the preview, then use the approved Azure deployment workflow. Syncing this infrastructure commit into the VM maintenance checkout does not require an application rebuild or service restart.

Persistent /etc/gradient/app.env contains only non-secret provider configuration. ExecStartPre uses VM identity and an explicit named-secret allowlist to write /run/gradient/provider.env with owner gradient and mode600. Only app AI/DB secrets are readable by the VM identity. Admin SSH/DB secrets are operator-only; never restore vault-wide app read. Do not print environment files or /proc environments.

MODEL_PROVIDER=azure, deployment gradient-gpt-6-1-sol, endpoint https://llmmodelsathya.openai.azure.com/, MEDIA_ENABLE_MODEL=1, timeout60, estimated prices2/10 per million tokens, budget0.50/run. The budget is soft and successful-call estimates differ from billing/retries. Local mode defaultsOFF. Existing classifier/parsing/fallback remains. No evaluator API or key material is served.

## Services, backup and restore

    sudo systemctl status gradient-api nginx
    sudo systemctl list-timers gradient-backup.timer gradient-health.timer
    curl -fsS http://127.0.0.1:5173/api/media/health
    sudo python3 /usr/local/bin/gradient-backup --force

The wrapper dispatches to PG custom dump+matching disk artifacts when PostgreSQL is active. Writers are quiesced; busy jobs defer backup. Keep seven successful PG copies and retain SQLite rollback backups. PG credentials are fetched into memory; pg_dump receives credentials through environment, not argv. Restore drills create a separate database; never overwrite production. With approved operator identity, use python -m scripts.azure.postgres_vm restore-drill <exact-backup-path>. It transports only the required admin credential through encrypted SSH stdin and prints metadata only. A custom restore already verified1297files and exact row hashes. Managed-server PITR and full AzureVM restore were not tested.

VM Enhanced backup policy retains seven daily points/two-day instant snapshots. First job completed successfully. Managed PG first automatic Full backup was observed. Existing AMA/DCR/workspace ingestion includes heartbeat/CPU/memory/disk. Notification recipients are unconfigured.

## Native local PostgreSQL clone — ready

Actual local PostgreSQL17.9 runs only on localhost:15433, database gradient_media (same name as Azure), app role gradient_clone_app. This is a separate user-owned cluster under ignored .local-tests/native-postgres/data; existing PostgreSQL service5432 and existing user apps were not modified. TLS1.3/verify-full pins the local localhost certificate. Credentials are generated locally, ACL-protected and ignored; .env contains only the app credential, not the local admin credential.

The production snapshot and matching1,297files were copied to ignored .local-tests/native-clone/app. All25objects/207events and raw JSON hash matched before six known path-field rebindings. Rebinding preserved all other JSON lexemes, IDs, revisions, timestamps and historical fingerprints. Old result/evidence/outbox files remain intact. Local code runs from this isolated serving copy so Windows paths/PIDs never affect Azure production or the user's old data/runs/outbox.

Local UI **http://localhost:5173/** uses IPv6::1 with a separate frontend copy/cache. API **http://127.0.0.1:18001/api/media/health**. Existing user IPv4 services127.0.0.1:5173/8000 remain running; do not confuse them with the new native-local runtime. SSH/VPN is not required; the obsolete task-owned DB SSH forward was stopped. The earlier Azure gradient_local development database is retained unused and is not the local-machine server.

The app is currently running. For later code updates, wait for jobs to finish, then:

    powershell -NoProfile -File scripts/azure/stop-local.ps1
    uv sync --frozen --group demo --all-extras
    powershell -NoProfile -File scripts/azure/start-local.ps1

Start refreshes current working source into the isolated local app copy after checking no worker is active, starts the native cluster if needed and launches API/frontend in hidden windows. Existing unrelated user processes are preserved. Stop verifies recorded PID creation times/commands before stopping only task-owned API/frontend. Add -StopDatabase to stop this user-owned native cluster too; it never changes the existing system PostgreSQL service. Current PIDs/logs are in ignored .local-tests/local-processes.json.

Regenerate local ignored .env from this clone's protected app configuration with the repo Python: python -m scripts.azure.native_clone environment. Verify identity/TLS/current counts with python -m scripts.azure.verify_native. Local model defaultsOFF; the production GPT integration remains independently enabled. Preserved Bedrock/Anthropic libraries require no copied AWS credentials.

For cloned history, use demo author hosting.author@example.test and its saved flow; new users have their own filtered workspace. Historical approval fingerprints are preserved, not re-signed. Source changes can make historical proposals stale; create a new local run/approval rather than bypassing that guard.

Requested portable schema-only export is **postgresql_schema.sql at project root**. It came from actual Azure production pg_dump, omits rows/owners/privileges, and was applied to a fresh disposable native database: objects7columns/events4columns,4indexes,1identity sequence,0data rows. Only psql guard commands and public-schema IF NOT EXISTS portability were adjusted. It is an intentional deliverable, not an ignored data dump. Full clone/schema/routing evidence is in local-clone-report.md and ignored verification JSON.

## Known UI and access limits

Media Design/Report/Runs/Manage, pagination, schedule/evidence/usage and approver receipts were checked through local Playwright MCP against the VM IP. A saved Media URL can need one refresh when changing an already-open workspace. Test specs created by API without complete UI setup can show Unsaved; don't overwrite them just to clear that label. The legacy /console route requires the excluded evaluator-era API and displays404; do not expose it as a workaround. HTTP demo identity is not public production authentication. Source-IP restriction is not proof of private VPN routing.
