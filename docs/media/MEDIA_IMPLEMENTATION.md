# Connected Media Studio — implementation and verification

Updated 9 December 2026 on `media-plan-audit`. Scope: **Decision Intelligence → Media and Entertainment → archive-to-FAST launch decision**. This document describes the implemented local application. The [architecture plan](MEDIA_BACKEND_ARCHITECTURE.md) and [26-flow requirements catalogue](MEDIA_FLOW_REQUIREMENTS.md) remain the design and acceptance references. The [live implementation log](MEDIA_IMPLEMENTATION_LOG.md) records attempts, fixes and verification as they happened.

The Media path now executes the Python blocks through a persisted API/worker and presents actual rights, channel, schedule and economics results. The other Studio paths retain their original prototype behavior. A launch action writes an approved local outbox package; it does not launch a streaming service.

**Latest completion report:** [shared-template alignment, live Kimi run and screenshot fix](MEDIA_FINAL_IMPLEMENTATION_REPORT.md). The standalone Media layout has been replaced with the starter's shared components. Current verification is 188 regression tests and 45 expanded browser/HTTP/artifact checks, plus the final MCP walkthrough and connection-form regression.

## Run the local application

Use two PowerShell terminals from the repository root. The existing dataset is reused; these commands do not generate data.

```powershell
# Terminal 1: offline backend, one API process
.\scripts\start-media-api.ps1

# Explicit user-authorized live Kimi 3.1 mode instead of offline backend
.\scripts\start-media-api.ps1 -WithModel

# Terminal 2: frontend
cd frontend/roizor-studio
npm run dev -- --host 127.0.0.1 --port 5173
```

Open [local Studio](http://127.0.0.1:5173). The development proxy forwards `/api/media` to the backend. The environment and lock file declare FastAPI/Uvicorn alongside the existing block dependencies. Node packages remain in the frontend; Python packages remain in root `.venv`.

1. Continue through Studio sign-in, choose **Decision Intelligence**, define the **Media and Entertainment** use case, accept the six Media KPIs/guardrails and specify the approver. Select all five Media subject areas in the native Library chooser, choose **Show selected blocks**, and compose **Archive to FAST channel launch** through **Templates**. This is the verified manual path; a shortcut is not required.
2. Media reuses the Studio email automatically. The separate Connect Media screen and access-code mechanism have been removed. The local backend session is issued from the Studio email; the server assigns roles using `MEDIA_PROGRAMMING_HEAD_EMAILS`, configured in [local settings](../../config/media-local.env.example).
3. Keep `data/out` as the dataset path and click **Register dataset**. Public rows/documents are validated and copied into a frozen snapshot; `_key` is excluded.
4. Inspect the 16-stage flow, save a draft and click **Validate**, then **Test run**. The worker persists events/results; refreshing the browser does not restart it.
5. In **Report**, review GO/NO-GO candidates, USD economics, GO-only schedules, filtered rights pairs and source evidence. **Runs** exposes actual progress, usage and downloadable results.
6. Request programming-head approval. Use the existing account menu to log out, then sign in with a **different configured programming-head email**. In **Manage**, open the proposal's source run and review it before approving the exact proposal. No access code is needed. The startup example config contains a demo approver email to replace with the team's selected approver.
7. **Write approved local package** publishes the isolated package under `outbox/media/<proposal-id>/`. Repeating the action returns its existing receipt. Rejecting the proposal writes nothing.

Studio email sign-in remains a **local demo identity**, matching the starter. The server assigns roles from the configured approver-email list and enforces ownership/separation; the submitted email is not externally verified. No client-supplied role or obsolete code payload is accepted. Enterprise identity/SSO/public hosting are not claimed.

## Runtime and source boundaries

```mermaid
flowchart LR
    UI[ROIzor Media Studio] --> API[FastAPI: session / spec / jobs / review]
    API --> DB[(SQLite metadata and events)]
    DATA[Existing public data] --> SNAP[Frozen validated snapshot]
    API --> SNAP
    API --> WORKER[Separate Python worker]
    SNAP --> WORKER
    WORKER --> RUNNER[Same CLI runner and typed blocks]
    RUNNER --> RESULTS[Results / step outputs / usage]
    RESULTS --> UI
    RESULTS --> PROP[Immutable proposal digest]
    PROP --> HEAD[Programming-head approval]
    HEAD --> OUT[Approved local outbox package]
    KEY[Evaluator-only answer key] --> EVAL[Offline scorer]
    RESULTS --> EVAL
```

The System has no answer-key dependency. Registration permits an existing directory under repository `data`, copies an explicit public file set and checks its fingerprint before/after validation. Jobs recheck snapshot and code fingerprints. The evaluator reads the key separately after a System run.

Metadata, sessions, immutable snapshots, events and per-job outputs are under ignored `runs/media-studio/`. SQLite uses WAL and operation-scoped connections. A separate worker process runs the canonical CLI runner; the API does not execute the whole pipeline inside an async request. Heartbeats distinguish active jobs from interrupted processes. Recovery marks an interrupted job explicitly and allows a new run; it does not claim to resume a half-completed block.

## Executable flow

The protected first Media template is [usecase.yaml](../../usecase/usecase.yaml). API validation checks its installed manifests, typed settings, stage order, references and result mappings. Users can name/save/review the draft and move canvas nodes. This first connected template deliberately protects the canonical topology and judging settings; an arbitrary workflow compiler is not implemented.

| Stage | Implementation responsibility |
| --- | --- |
| `load_kpis` | Load public tables; derive dataset-clock calendar windows and demand/viewing inputs. |
| `infer_genre` | Correct noisy catalogue genres from synopsis/cast using the configured classifier. |
| `refresh_media_kpis` | Materialize corrected viewing/genre KPIs before opportunity decisions. |
| `spot_themes` | Find demand/event-supported territory/theme candidates. |
| `parse_contracts` | Parse public contract clauses, schedules, amendments and territory mappings. |
| `build_media_graph` | Construct title/series/contract/clause/holder/territory/region nodes and their links. |
| `review_contract_clauses` | Route unresolved cases through bounded graph tools when a model is injected; retain safe offline fallback. |
| `decide_rights` | Apply exclusion/music priority, canonical U1–U4 precedence and a full-week single-grant requirement. Partial grants cannot be unioned into clearance. |
| `verify_rights_evidence` | Require exact queue coverage and public source/title membership, clause references and supporting scope before clearance is schedulable. |
| `build_channels` | Select the eligible pool using corrected genres; withhold incomplete series while retaining feasible films. |
| `schedule_channel` | Construct the seven-day schedule, reference-slot durations, repeat spacing and series order. |
| `validate_media_plan` | Independently reject gaps/overlaps, incorrect durations/truncation, invalid rights/title scope, early repeats and episode sequence violations. |
| `forecast_economics` | Calculate per-title demand, latest applicable ad inputs, unique-title prep cost, stream cost and strict revenue-greater-than-cost decisions in USD. |
| `finalize_media_outputs` | Keep every candidate's channel decision but export schedule rows only for validated GO channels. |
| Programming-head approval | Bind review to an immutable dataset/code/run/revision/payload digest. |
| `launch_request` | Create the approved local plan/schedule/request files through the runner's approval boundary. |

The six new block directories are `refresh_media_kpis`, `build_media_graph`, `review_contract_clauses`, `verify_rights_evidence`, `validate_media_plan` and `finalize_media_outputs`. Blocks receive injected Store/Graph/Model dependencies; API, SQLite and process management stay outside them.

Territory execution reads `territories.csv` and queue/contract scope; it is not hardcoded to one country. The challenge still fixes the allowed 15-territory/6-region vocabulary. **GO-only** means final schedules belong to GO launch decisions; it is not a region flag.

## Agent, failure and approval behavior

Offline startup injects no model. Explicit model startup uses the verified default Sugan IAM profile and Kimi 3.1 through Bedrock Converse. The actual final Media run made 27 calls, estimated USD 0.193469, and passed the local scorecard. Known canonical ambiguity remains unclear; a model cannot override it. Genre/contract fallback caps and graph-review case/step/token/time limits remain enforced, with safe fallback. A single passing run is not a with/without research comparison. See [the final report](MEDIA_FINAL_IMPLEMENTATION_REPORT.md) for exact configuration and billing-estimate limits.

Source evidence uses official filenames and composite row IDs or file-local clause references. The API resolves evidence only from the run's public snapshot. Dates/types and literal source grounding are checked before downstream decisions. These automated checks are not a substitute for human contract-semantic review.

Cancellation preserves completed earlier outputs with `complete=false`. Partial/failed runs cannot request approval. Optimistic revision conflicts, cross-user requests, forged roles, stale code/data/specs, wrong digests, expired/rejected proposals and author self-approval are rejected. Approval is required over the exact digest; editing the draft requires a new run/proposal.

Emission uses a unique staging folder, checksummed manifest, atomic publication and a persisted receipt. Repeated publication returns the receipt instead of creating another package. Startup reconciles an interrupted writing receipt. This is a single-machine/single-API-process design; distributed delivery guarantees are not claimed.

Minute-only schedule serialization cannot represent a fractional slot such as 60.5 minutes exactly. No mentor-approved rounding rule was supplied. Such a slot fails explicitly with a reason; the current dataset uses integral slots. No silent rounding alternative has been invented.

## API and UI mapping

Implementation: [app.py](../../demo/media_api/app.py), [worker.py](../../demo/media_api/worker.py), [dataset snapshots](../../demo/media_api/datasets.py), [public row validator](../../demo/media_api/validation.py), [repository](../../demo/media_api/repository.py), [MediaStudio](../../frontend/roizor-studio/src/components/studio/MediaStudio.tsx).

| UI action | API under `/api/media` |
| --- | --- |
| Connect/disconnect | `POST/GET/DELETE /session`; HttpOnly, SameSite cookie and local-origin checks |
| Load installed flow | `GET /catalog` |
| Register/list public snapshots | `POST/GET /datasets` |
| Create/save/validate draft | `POST/GET /specs`, `PUT /specs/{id}`, `POST /specs/{id}/validate` |
| Start/list/view/cancel run | `POST /specs/{id}/runs`, `GET /runs`, `GET /runs/{id}`, `POST /runs/{id}/cancel` |
| Poll persisted progress | `GET /runs/{id}/events?after=...` |
| Rights/channel/schedule report | `GET /runs/{id}/summary` and `/records/{kind}` with filters/pagination |
| Source evidence/download | `GET /runs/{id}/evidence`, `/artifacts/{name}` |
| Request/review/decide/publish | `POST /runs/{id}/proposals`, `GET /proposals`, `POST /proposals/{id}/decision`, `/emit` |

The browser persists only the backend spec reference needed for its local Studio context. The backend owns run/role/revision/approval truth. Run-result fetches require the selected ID to match the loaded run, preventing stale requests during role/run switches.

## Verification evidence and limits

Current machine-readable source/data checks: [implementation canonical results](audit/MEDIA_IMPLEMENTATION_CANONICAL_RESULTS.json). They contain **50 checks: 49 pass, one fail**. The remaining failure is the missing `research/hand_labels.csv` human deliverable. Repository schema equality and current output evidence names now pass. This is a check count, not a data-quality percentage. The initial [47/3 audit](audit/MEDIA_CANONICAL_VALIDATION_RESULTS.json) is retained unchanged as historical evidence.

The original 616 input files are SHA-256 checked against the baseline inventory. No dataset was regenerated or edited. The official schema in `data/SCHEMA.md` matches the supplied reference byte-for-byte.

Latest verification passed **188 non-generation tests in 405.12 seconds** and **45/45 expanded browser/HTTP/artifact checks**, followed by the live MCP Media walkthrough. The 45-case suite was rerun after the connection screen/access-code mechanism was removed. The later scroll corrections passed focused wheel/keyboard, eight-layout, sample-template and MCP checks plus a production build. The [Kimi scorecard](audit/MEDIA_KIMI_SCORECARD.md) passes seed-42 gates: 1,500/1,500 rights, 6/6 opportunities GO, 0/3 traps GO and six valid schedules, with 528 slots and 27 live model calls. The earlier 174/10 offline checkpoint remains archived. The frontend chunk advisory remains.

Build, regression and real-browser outcomes are recorded in the [live log](MEDIA_IMPLEMENTATION_LOG.md) and final [verification record](audit/MEDIA_IMPLEMENTATION_VERIFICATION.json). The [document/input integrity check](audit/MEDIA_IMPLEMENTATION_DOCUMENT_VALIDATION.json) verifies local file links, original dataset hashes and official schema equality. New test cases, screenshots, browser results, job outputs and access codes stay local/ignored as requested. Existing block-test expectation edits also remain local. The repository's contract requires block test files; publication of a fresh-clone test deliverable is therefore a separate unresolved packaging item while the user's local-only instruction applies. Do not equate this checkout's passing tests with an independently verified fresh clone.

Local-only browser evidence is under `.local-tests/media/`: connected design, real report, source evidence, approved package and narrow dark-mode screenshots. They are not copied into tracked documentation. The older [10-screen UI guide](MEDIA_UI_FLOW.md) documents the original Marketing scaffold and is historical, not evidence of this connected Media build.

Remaining submission/release work:

- Complete approximately 100 blind human labels, disagreement analysis and independent semantic/inventedness review. Do not fill them from the key.
- Exercise fresh seeds/generator self-checks and mentor/other-team data when authorized. This task intentionally did not regenerate data.
- Measure the statement's research comparisons and every claimed technique with/without it, including provider costs and decision changes. Current seed agreement is not hidden-seed proof.
- Resolve the fractional-slot precision policy with the mentor if such allowed inputs must be scheduled.
- Resolve required test distribution before asserting fresh-clone `make check` readiness. New Playwright tests remain local regardless.
- Replace local demo identity before public/production deployment, and complete the required decision note, video/team deliverables and final judging procedure.

Implementation changes are local and uncommitted at this checkpoint. Git hosting policy remains GitHub-only (`spoc`); the Bitbucket remote is retained but receives no pushes.
