# Gradient Azure deployment plan — executed

Status: Validated and Deployed. Updated 9 December 2026. Historical plan/validation preserved in ignored .azure/artifacts/deployment-plan-history.md. Current evidence: deployment-report.md, postgresql-migration-report.md, operations.md and playwright-verification.md.

## Approved scope

User approved VM hosting, 8GiB RAM/32GiB data, VM-IP access, Git/runtime setup, administrator credential storage, GPT6.1Sol integration, then all-current-SQLite migration with persistence-only code changes. They approved nearby supported PG region, minimum32GiB storage, local isolation, GitHub publication/sync and exact VPN /32 allowlisting. Pauses were honored and explicit resumes restored execution. No unrelated business/contract changes, HA/replicas or Bitbucket pushes.

## Implemented architecture

- Subscription dcc2aac6-e6ba-4f21-92aa-16ce37e462d8, RG rg-hack-prism. VM gradient-sample-vm in EastUS, B2as_v2, 2vCPU/8GiB, 30GiB OS+32GiB data StandardSSD. Durable /srv/gradient, immutable releases, static Nginx SPA, single loopback API/systemd subprocess workers.
- PG gradient-sample-pg-7nh5lh in EastUS2, PG16, B1ms1vCPU/2GiB, 32GiB PremiumSSD, auto-growthDisabled, 7-dayLRS backups, noHA. Private VNetDB_VNET_CIDR, delegated subnetDB_SUBNET_CIDR, bidirectional global peering/private DNS to existing VM; public DB accessDisabled, VM-only5432 and verify-fullTLS.
- Existing Key Vault, VM identity, monitor workspace/AMA/DCR and Enhanced7-dayVM backup reused. Named app-secret read scopes only; both administrator secrets denied to MI.
- Existing AI account: gradient-gpt-6-1-sol deployment, gpt-6.1-sol2026-09-29, GlobalStandard10units/10kTPM/10RPM, Microsoft.DefaultV2, NoAutoUpgrade. DeepSeek unchanged.
- HTTP/SSH/KeyVault allow only approved operator/VPN /32s supplied through ignored parameters. Previous IP retained until VPN path proven. No DB public opening or new VPN gateway.

## Validation proof

Foundation Bicep, ARM and what-if passed. B2s capacity rejection resolved within EastUS using Basv2; image OS minimum30GiB verified. 8GiB resize retained VM/disks. Linux npm/native venv, live GitHub read, origin/source guards, browser VM-IP, service restart/reboot, SQLite/artifact restore and monitor ingestion passed. First VM backup Completed14:14:37UTC.

GPT clean Bicep/ARM validation and what-if Create1/Ignore17 passed; actual deployment Succeeded. Scoped secret/bootstrap checks passed. Actual structured adapter and Media provider runs demonstrated compatibility; $0.50/run remains a soft pre-call budget.

PG capabilities: EastUS restricted, EastUS2 unrestricted with PG16/B1ms/32GiB. infra/postgres.bicep compiled; secure ARM validation Succeeded/errornull, what-if Create9/Ignore17 with no Modify/Delete; actual deployment Succeeded/Ready. Private DNS/TLS/role checks passed. All13objects/141events exact ordered row hash88cf7bc4ad9f2d5880fbbf4200c40e895c7a466464329cbd2ebcf7dd51b83ce7 copied; sequence preserved. Eight-way admission, nested reads, rollback/JSON/cursor/revision and actual API/worker/approval/idempotency passed. Combined PG+GPT run25calls/$0.056986 completed. Current custom dump+artifact restore1297files and actual VM reboot hashes/sequence passed; managed automatic Full backup observed.

## Delivery safeguards

Publish reviewed persistence code/deps/tests, infrastructure, hosting/migration/backup/local helpers and sanitized operations docs to GitHub spoc/media-updates only. Preserve Bitbucket origin. Ignore secrets/operator IP parameters/bundles/compiled templates/logs/screenshots/recommendation drafts. Compare VM/local serving files before commit, then authorized push and local/VM ff-only sync, followed by guarded drained deployment. Preserve all data/backups and compatible SQLite rollback.

Native local clone completed: current Azure25objects/207events and1,297matchingfiles restored exactly before six local path-field rebindings, preserving numeric lexemes and historical fingerprints. User-owned PostgreSQL17.9/TLS on localhost15433, database gradient_media, isolated app role; existing system service untouched. Native local worker and approval/idempotency tests passed without model spend and without SSH/VPN. Cloud source hash remained unchanged. Real root postgresql_schema.sql exported/validated with2tables/11columns/4indexes/1identitysequence andzero data. Publish the reusable native helpers/schema/docs and synchronize Git checkouts; application core remains identical to the published e80b248 production release.
