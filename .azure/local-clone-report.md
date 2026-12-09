# Native local PostgreSQL clone — complete

Verified 9 December 2026. This is an actual PostgreSQL17.9 process on this Windows computer, not an Azure connection through SSH/VPN. Database name **gradient_media** matches Azure production as requested; host **localhost**, port **15433**, app role **gradient_clone_app**, TLS1.3/verify-full. Native API **http://127.0.0.1:18001**; local UI **http://localhost:5173/**. Model use defaultsOFF.

## Exact source/restore reconciliation

A consistent current Azure production gradient_media snapshot was taken through its VM/private path. The encrypted transfer SHA256 matched. The dump and matching public data/snapshots/results/outbox were restored into a fresh isolated local database and ignored app directory. No existing user database or system PostgreSQL service was overwritten.

| Kind/table | Azure snapshot | Local before path mapping |
|---|---:|---:|
| dataset objects |3|3|
| emission objects |1|1|
| job objects |3|3|
| proposal objects |2|2|
| session objects |11|11|
| spec objects |5|5|
| **objects total** |**25**|**25**|
| **events** |**207**|**207**|

Full ordered row/value hash on both sides: d93608c37dad76acb3ab81068a59f5fd19cfe7e852fd6b71207fa018cd856ae9. Sequence207 was restored, so next expected208. All1,297manifest files matched. This snapshot includes actual post-migration cloud activity, not just the earlier SQLite13/141 baseline or fixtures.

Only six objects needed known root path strings rebound: dataset path/source and job folder fields. A token-span replacement preserved all unrelated raw JSON, numeric/decimal lexemes, IDs, revisions, timestamps and types. Post-rebinding hash685fed49191231fc3c5d3d7a7d44d31d9e81433feb5443d5f584b87549ecc465 differed intentionally; counts stayed25/207. Historical code fingerprints/approvals were not re-signed. Result/evidence/outbox file hashes remained unchanged. New runs use compatible current local source and fresh approval guards.

## Runtime and isolation evidence

Identity query returned gradient_media / gradient_clone_app / loopback /15433 / PostgreSQL17.9 onWindows. The app role lacks schema CREATE/admin powers. New cluster files and credentials have user-only ACLs; .env contains only app credentials and remains ignored. A localhost certificate is verified, not a disabled-SSL workaround. Existing system PostgreSQL17 service5432 was untouched; installed binaries were reused because its password was not assumed or copied.

The native app runs source/artifacts from ignored .local-tests/native-clone/app. Start helper refreshes local working source there while workers are idle. This prevents writing VM paths or overwriting original local datasets/runs/outbox. The obsolete task-owned Azure-dev API/SSH DB forward was stopped; native health still passed. Existing user frontend/API on IPv4 ports5173/8000 were preserved. Native frontend has a separate cache and IPv6localhost5173, proxying to18001.

Actual native API and Windows subprocess worker completed in46.054s:1,500rights/9channels/528slots/1,480titles,0modelcalls/$0. Session/origin checks, duplicate request, busy-worker409, author approval403, different approver, duplicate local emission, rejection no-write and logout401 passed. After this controlled local activity the checkpoint contained32objects/282events; subsequent browser sign-ins can add sessions. This growth is local test activity, not a clone mismatch. Current exact counts are recorded in ignored .local-tests/native-clone/verification.json.

Old cloned run a1148c36315378de372525ee and public evidence contracts/C0001.md were read through the native API; summary1,500pairs/9channels/528slots matched. Local Playwright opened the UI/health endpoint; detailed Media screens were already verified against the Azure VM IP. No additional paid model benchmark was run. The earlier temporary Azure development DB test timed out and was superseded; it is not the evidence for this native setup.

A post-clone Azure read still returned25objects/207events and exactly d93608... source hash. The cloud source, original SQLite, Azure backups and production files were preserved. Azure gradient_local is an earlier unused development database on the managed server, retained without deletion; it is separate from this native cluster.

## Requested schema export

**postgresql_schema.sql** in the project root is an actual Azure production schema-only pg_dump export, with no rows, owners, privilege grants, passwords or connection strings. Portable edits remove psql-only guard commands and allow an existing empty public schema. A fresh disposable native database applied it successfully: objects7columns (kind,id,owner,revision,state,body,updated), events4columns(seq,job,at,body),2primary keys,2lookup indexes (4indexes total),1identity sequence,0rows. The file is intentionally versioned; raw data dumps stay ignored.

## Git and operation

Production code/infra/helpers were published as e80b248 on GitHub spoc/media-updates and deployed to the VM. Canonical Git blobs match actual VM serving files; Git LF normalization differs from the earlier manual mixed-ending overlay, whose historical fingerprints remain frozen. Native helpers/schema/docs are a follow-up operations commit with no production application-core change. GitHub only; Bitbucket origin receives no writes. Final local/remote/VM identities are in ignored Git-sync evidence.

Use the start/stop/verify commands in operations.md. Local DB data, app credentials, certificate private key, source dump, cloned files, logs and screenshots are ignored. Do not re-run init/restore over this database: those operations refuse existing destinations. Future refreshes should use a separately named new clone or an explicitly reviewed backup/restore procedure.