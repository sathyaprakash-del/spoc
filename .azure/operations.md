# Gradient operations

Current hosting uses PostgreSQL and the existing Azure GPT adapter. Detailed evidence is in deployment-report.md and postgresql-migration-report.md. No secret values belong in this document or Git.

## Hosted app and access

Open http://20.127.102.236/ from an approved operator/VPN egress /32. HTTP80 and SSH22 are source-restricted public endpoints, not a private Azure VPN. PostgreSQL is private with public access disabled. Nginx validates the exact VM-IP browser Origin before mapping to the unchanged localhost API protection. Backend is 127.0.0.1:8000. Email-only demo identity remains; approver programming.head@example.test must differ from author.

The requested VPN /32 was added to NSG, Nginx and Key Vault. Exact current addresses are in ignored .azure/network-access.local.json and Azure runtime configuration. Previous /32 remains until the VPN client connects and its actual egress/access is tested. Do not remove working access based only on a VPN server screenshot. Do not open5432 publicly or broaden SSH/web to all addresses.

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

Production database gradient_media, app role gradient_app, server gradient-sample-pg-7nh5lh in EastUS2. Objects/events are the only application tables. PG16/B1ms/32GiB, auto-growthDisabled, seven-day backup, noHA. VM reaches privateDB_PRIVATE_ADDRESS over peering; sslmode verify-full and trusted CA required.

Persistent /etc/gradient/app.env contains only non-secret provider configuration. ExecStartPre uses VM identity and an explicit named-secret allowlist to write /run/gradient/provider.env with owner gradient and mode600. Only app AI/DB secrets are readable by the VM identity. Admin SSH/DB secrets are operator-only; never restore vault-wide app read. Do not print environment files or /proc environments.

MODEL_PROVIDER=azure, deployment gradient-gpt-6-1-sol, endpoint https://llmmodelsathya.openai.azure.com/, MEDIA_ENABLE_MODEL=1, timeout60, estimated prices2/10 per million tokens, budget0.50/run. The budget is soft and successful-call estimates differ from billing/retries. Local mode defaultsOFF. Existing classifier/parsing/fallback remains. No evaluator API or key material is served.

## Services, backup and restore

    sudo systemctl status gradient-api nginx
    sudo systemctl list-timers gradient-backup.timer gradient-health.timer
    curl -fsS http://127.0.0.1:5173/api/media/health
    sudo python3 /usr/local/bin/gradient-backup --force

The wrapper dispatches to PG custom dump+matching disk artifacts when PostgreSQL is active. Writers are quiesced; busy jobs defer backup. Keep seven successful PG copies and retain SQLite rollback backups. PG credentials are fetched into memory; pg_dump receives credentials through environment, not argv. Restore drills create a separate database; never overwrite production. With approved operator identity, use python -m scripts.azure.postgres_vm restore-drill <exact-backup-path>. It transports only the required admin credential through encrypted SSH stdin and prints metadata only. A custom restore already verified1297files and exact row hashes. Managed-server PITR and full AzureVM restore were not tested.

VM Enhanced backup policy retains seven daily points/two-day instant snapshots. First job completed successfully. Managed PG first automatic Full backup was observed. Existing AMA/DCR/workspace ingestion includes heartbeat/CPU/memory/disk. Notification recipients are unconfigured.

## Native local clone work

The user superseded the temporary Azure development-DB path and requested a full actual local PostgreSQL clone. Native local setup is being completed separately from the verified production publication. The Azure gradient_local database is an earlier development database, not PostgreSQL running on this computer; it is retained without deleting data. Do not run local workers against gradient_media, whose records contain VM paths/PIDs. The native clone must use a fresh local cluster/database, restore an exact production snapshot and matching artifacts, verify hashes before local-only path rebinding, and operate without VPN/SSH forwarding. Final local commands and evidence will be added after that verification. Existing user local services remain untouched.

## Known UI and access limits

Media Design/Report/Runs/Manage, pagination, schedule/evidence/usage and approver receipts were checked through local Playwright MCP against the VM IP. A saved Media URL can need one refresh when changing an already-open workspace. Test specs created by API without complete UI setup can show Unsaved; don't overwrite them just to clear that label. The legacy /console route requires the excluded evaluator-era API and displays404; do not expose it as a workaround. HTTP demo identity is not public production authentication. Source-IP restriction is not proof of private VPN routing.