# Media in Decision Intelligence — UI Flow and Screenshots

**Current local checkpoint, 9 December 2026:** See the [final implementation report](MEDIA_FINAL_IMPLEMENTATION_REPORT.md) and [machine verification](audit/MEDIA_FINAL_VERIFICATION.json) for shared-template alignment, the connection-form fix, live Kimi 3.1 run and current verification. Earlier counts/planning text below are historical where superseded. The separate connection gate and access-code mechanism have now been removed; Media reuses the Studio email with server-configured local roles.

**Current status, 9 December:** a real Media entry and connected API/worker/report/approval path are now implemented. Read [the implementation guide](MEDIA_IMPLEMENTATION.md). The ten screenshots below remain the original planning captures; new verification screenshots are local-only under `.local-tests/media/`.

Canonical alignment, 9 December: use the [official version-1 schema](../references/Statement_7_Media_SCHEMA.md), [current audit](MEDIA_CANONICAL_SCHEMA_AUDIT.md) and updated backend plan. Proposed Media reports use USD, canonical source/IDs, and GO-only schedule exports; all considered no_go candidates remain visible with reasons. Business area, subject-area and KPI mappings are specified in the plan's final readiness section. Screenshots remain evidence of the original prototype, not newly implemented Media behavior.

Reviewed 8 December 2026. Scope: the Media launch-decision feature only.

Read this alongside the [backend architecture plan](MEDIA_BACKEND_ARCHITECTURE.md). The images below are actual screenshots of the running Studio, captured in an isolated browser session named **Media Architecture**, at a 1600 × 1000 viewport. The user's in-progress use case was not changed.

**Historical planning capture:** at capture time the Studio had no Media business area or Media block palette. To inspect the existing Decision Intelligence shell, the review session used Marketing as a temporary scaffold and entered Media goal/decision text. Marketing and its retail guardrails in these screenshots are inherited prototype content, not the proposed Media design. No screenshot shows a completed backend integration.

## The proposed user journey

```mermaid
flowchart LR
    A[Decision Intelligence] --> B[Media and Entertainment]
    B --> C[FAST channel launch]
    C --> D[Choose dataset and territories]
    D --> E[Review Media block flow]
    E --> F[Validate]
    F --> G[Test: real pipeline, dry run]
    G --> H[Rights, schedule, economics report]
    H --> I[Programming-head approval]
    I -->|Approved immutable proposal| J[Write local outbox package]
    I -->|Rejected or expired| K[No write; revise proposal]
```

The proposed target business-area label is **Media and Entertainment** and its initial subject area/template is **FAST channel launch**. There is one Media feature; there is no need to build the other industries or unrelated ROIzor navigation destinations.

## 1. Select Decision Intelligence

![Existing kind selection with Decision Intelligence selected](screenshots/01-decision-intelligence-kind.png)

**Existing options:** Analytics Automation, Decision Intelligence, Process Automation, Process Optimization, a sentence-based draft input, Continue, and sample entry.

**Media flow:** retain Decision Intelligence. The question is whether a themed FAST channel should launch in a territory, supported by title-level rights, a valid schedule, and economics. Approval belongs to the programming head.

**Backend link:** creating the spec should persist `statement=7`, `kind=decision`, the Media template version, owner, dataset reference, territory scope, and policy revision. The other kinds can remain available in the shared prototype, but they are outside this implementation.

## 2. Add the missing Media area

![Current business-area options showing no Media option](screenshots/02-business-area-options-no-media.png)

**Observed:** the menu is a Retail workspace with Marketing, Merchandising, Finance, and additional placeholder functions. Media is absent. The wider source taxonomy provides three populated business areas plus placeholder choices in the setup UI.

**Required change:** add a Media and Entertainment business-area entry and a FAST channel launch subject area. Replace the Retail workspace label for this feature with the correct Media context. Retain the generic controls.

**Backend link:** `GET /api/media/catalog` should return the allowed dataset schema, Media subject area, real block registry and settings, and template. Do not make Media a renamed Marketing use case backed by marketing tables.

## 3. Define the Media decision

![Existing Decision Intelligence setup populated with Media goal text using a temporary Marketing scaffold](screenshots/03-decision-setup-scaffold.png)

**Existing options:** goal, decision, cadence, guardrails, approver, no-response policy, target system, and Continue to Studio.

**Target Media fields:**

| Field | Proposed value / behavior |
| --- | --- |
| Business area / subject | Media and Entertainment / FAST channel launch |
| Goal | Find a viable themed channel in the archive and request approval for a local launch package. |
| Decision | Per channel/theme and territory: `go` or `no_go`. Per queued title/territory: `cleared`, `not_cleared`, `unclear`. |
| Dataset | Registered synthetic or cross-team data folder; show binding schema status and dataset fingerprint. |
| Dates | `as_of_date` from the dataset; derived launch week from +7 through +13 days inclusive. |
| Territory filter | Optional interactive scope; the judging/eval profile always processes the full rights queue. |
| Agent policy | Bounded uncertain-case count, step/call/token/cost/time caps, and fail-closed fallback. |
| Guardrails | FAST only; every launch-week day covered; unclear never scheduled; schedule rules; approval before outbox write. |
| Approver | A verified programming-head identity; a text role is only descriptive in the current UI. |
| No response | Keep pending, then expire; never auto-launch. Exact reminder timing is configurable rather than a statement rule. |
| Target | Local outbox only. No actual streaming or external platform connection. |

The inherited “Margin floor 15%” and similar retail proposals must be replaced. A cadence is a run trigger; it must not change the statement's fixed launch-week calculation.

**Backend link:** save the spec, dataset and policy revision. Validate it server-side. Fixed judging parameters are read-only in the judging profile; research variants are separately labeled.

## 4. Replace the empty generic canvas with the Media template

![Existing generic Decision Intelligence canvas showing Sense, Decide, Approve and Act](screenshots/04-decision-canvas-scaffold.png)

**Observed:** the generic starter has Trigger → Approval → Write, plus a rejection path; the Sense and Decide columns are empty. It is a useful shell, not a complete Media system.

**Target stages:**

| Canvas stage | Media nodes |
| --- | --- |
| Sense | Load/KPIs; infer genre from synopsis; find themes; build runtime knowledge graph; parse contracts. |
| Decide | Bounded rights agent for unresolved clauses; deterministic rights decisions; evidence verification; build channels; schedule and validate; forecast go/no-go. |
| Approve | Programming head reviews the exact channel plan, evidence, schedule, forecast, and immutable proposal digest. |
| Act | Write only the approved proposal's local outbox package. |

**Backend link:** compile the approved Media graph template to typed block steps and versioned `usecase.yaml`. Layout coordinates are separate from execution dependencies. The backend rejects invalid connections, unknown block types, missing references, or bypassed approval/validation nodes.

Audit refinement: materialize validated clean data and refresh genre-corrected KPI aggregates before their consumers. Both channel selection and `results.rights` must consume the same verified rights; exported schedule rows must be the rows independently validated. These dependencies must be visible in the Media template, not hidden behind a generic successful Test run badge.

## 5. Configure a block and the approval gate

![Existing Approval properties panel](screenshots/05-approval-properties.png)

**Existing options:** block-specific settings, display name, description, on/off, connections, output examples, duplicate/delete, Back/Next.

**Media behavior:** show settings from actual Python block manifests. Include run-derived output/evidence rather than static samples. Approval shows the authorized programming head and the proposal revision. Critical nodes cannot be switched off or removed in an executable Media profile.

**Backend link:** settings update the draft revision. Any dataset, graph, title, schedule, forecast, or policy change invalidates prior validation and approval. Node-level errors return field paths so the properties panel can focus the correct setting.

## 6. Run a real dry-run job

![Existing test-run panel on the Decision Intelligence scaffold](screenshots/06-test-run-panel.png)

**Existing options:** Payload, Triggers, Errors, Timeline, Runs, and Start test run. The current animation uses simulated time.

**Media behavior:** Test run starts the actual Python pipeline in dry-run mode. Show per-node queue/running/completed/skipped/failed states, real duration and model usage, fallbacks, and validation errors. Pending approval is displayed without waiting during eval/demo; no outbox file is written.

**Backend link:** `POST /api/media/usecases/{id}/runs` returns a job immediately. Poll its persisted status/events. Payload is the actual dataset/policy metadata; Errors comes from worker failures and domain validators; Timeline comes from node events.

## 7. Review a Media report, rather than sample business KPIs

![Current prototype Report, which still shows inherited sample data](screenshots/07-report-current-prototype.png)

The current screen's figures and recommendations are sample data. Retain the report layout primitives but replace its data model and sections for Media:

1. Opportunity table: theme/topic, territory, uplift, cleared slot hours, revenue, cost, margin, go/no-go reason.
2. Rights queue: every pair, searchable/filterable by label, territory, title, uncertain reason, and contract.
3. Clause evidence drawer: exact quote, file-local clause reference, effective amendment chain, territory/FAST/date coverage.
4. Channel package: selected title IDs, corrected genre, year fit, and exclusions.
5. Seven-day schedule: local start/end, episodes, ad-adjusted duration, repeat spacing, and validation results.
6. Economics breakdown: transparent per-title formula contributions and unique-title preparation cost.
7. Approval proposal: ready to submit, pending, approved, rejected, expired, invalidated, or outbox-written.

**Backend link:** report endpoints return materialized run artifacts. Filters/pagination must not trigger another model run. Evidence links resolve only within the authorized dataset and run.

## 8. Inspect execution history

![Existing Runs screen](screenshots/08-runs-current-prototype.png)

**Existing options:** Test, Sandbox, Live run summaries, expandable steps, duration, skip reasons, and links to the relevant node/report.

**Media behavior:** use persistent job/run records with dataset, spec, code, and policy revisions. Label execution modes accurately: **Dry-run recommendation**, **Approved local outbox**, and **Evaluation**. Avoid presenting a mock “Live” tab as an actual streaming channel.

**Backend link:** list run summaries and request one run's nodes, artifacts, events, and usage. A browser refresh reattaches to the existing job; it does not start another run.

## 9. Make readiness authoritative

![Existing Manage readiness checklist](screenshots/09-manage-readiness.png)

**Existing options:** Lifecycle, Readiness, Owner, History, and Fix navigation.

**Media checks:** binding inputs valid, all rights-queue pairs answered, cited clearances verified, all scheduled titles cleared, schedule continuous and compliant, forecast reproducible, go/no-go calculated, programming-head approval current, and outbox target constrained locally.

Evaluation pass/fail against `_key` is visible only in the evaluator/developer view when a key is supplied. Operational readiness cannot secretly read the answer key.

**Backend link:** one server-side validation result feeds both Manage and the final write gate. “Tested” means a completed run with its actual outcome; it never means a simulated or skipped run has passed the statement.

For the Media path, the target is local outbox only; inherited ERP/real-write choices are unavailable. Use explicit Request approval / Write approved local package actions rather than implying that Go live starts streaming. Preserve the same node/field error and evidence navigation in narrow layouts and both themes. Draft edits, undo/redo, cross-tab saves, poll retries and reconnect must use revisions; an old run or approval badge must not be presented as validation of a newer draft.

## 10. Keep the Studio Assistant distinct from the rights agent

![Existing keyword-based Studio Assistant](screenshots/10-assistant-current-prototype.png)

**Observed:** the existing Assistant explains the page and suggests edits using browser keyword matching. It is not the Media rights agent.

**Media behavior:** the canvas can retain this helper initially. The domain rights agent runs inside the bounded backend pipeline with contract search, catalogue/demand, and runtime-graph tools. It produces validated evidence-bearing results, not UI chat messages as execution truth.

**Backend link:** the UI may display the rights agent's tool trace and stop reason. Any future conversational edit proposal must go through the same draft validation/revision API. The Assistant cannot approve a launch, override `unclear`, read `_key`, or bypass required nodes.

## Implementation order for this UI

1. Add the Media taxonomy/template and manifest-backed block palette.
2. Replace local-only spec saving with a backend draft adapter.
3. Connect Validate and Test run to the real Media runner; persist jobs and progress.
4. Implement the rights/evidence, channel, schedule, and economics report from actual artifacts.
5. Add authenticated programming-head decisions and an approval-bound local outbox action.
6. Connect Manage/History to the same authoritative validation and audit records.

No app screens or backend behavior were changed to create this guide. These are implementation requirements, supported by the current-screen captures and the [architecture plan](MEDIA_BACKEND_ARCHITECTURE.md).

For the PDF-by-PDF comparison, corrected interpretations, and detailed edge-case acceptance catalogue, see the [architecture audit](MEDIA_ARCHITECTURE_AUDIT.md).
