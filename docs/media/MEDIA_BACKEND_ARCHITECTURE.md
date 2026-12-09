# Media Decision Intelligence — End-to-End Backend Architecture Plan

**Current local checkpoint, 9 December 2026:** See the [final implementation report](MEDIA_FINAL_IMPLEMENTATION_REPORT.md) and [machine verification](audit/MEDIA_FINAL_VERIFICATION.json) for shared-template alignment, the connection-form fix, live Kimi 3.1 run and current verification. Earlier counts/planning text below are historical where superseded. The separate connection gate and access-code mechanism have now been removed; Media reuses the Studio email with server-configured local roles.

Prepared 8 December 2026; reviewed against all 5 statement pages and all 10 handbook pages on the same date; updated 9 December against the newly supplied official version-1 schema. **Scope: Decision Intelligence → Media and Entertainment → launch a themed FAST channel from the archive.**

**Implementation checkpoint, 9 December:** the connected Media path is implemented and exercised locally. Read [current implementation and verification](MEDIA_IMPLEMENTATION.md) for executable commands, actual stage/API/UI behavior, evidence and remaining gates. The design sections below retain target requirements; they do not claim every acceptance scenario has been executed. The [live log](MEDIA_IMPLEMENTATION_LOG.md) records failures and reruns.

The initial [canonical schema audit](MEDIA_CANONICAL_SCHEMA_AUDIT.md) found 47/50 checks passing. The [post-implementation recheck](audit/MEDIA_IMPLEMENTATION_CANONICAL_RESULTS.json) now has 49/50 passing: unchanged official repository schema and canonical output evidence are fixed; human labels remain absent. Original input data is unchanged. Review branch: `media-plan-audit`.

The [requirements and edge-case audit](MEDIA_ARCHITECTURE_AUDIT.md) supplies source coverage and required acceptance scenarios. The [10-screen UI walkthrough](MEDIA_UI_FLOW.md) is historical prototype evidence; current connected browser screenshots stay local as the user requested.

## 1. Architecture decision

Keep ROIzor Studio as the authoring and review UI. Add one Media template and a small Python API/worker layer around the existing Media blocks and CLI runner. The same typed blocks must power the UI, `make demo`, and `make eval`; the UI must not implement a separate decision engine.

Use deterministic code for data preparation, known contract wording, rights policy, schedule construction/validation, and economics. Add a bounded, tool-using agent only for unresolved contract interpretation. Keep the programming head's approval as an explicit gate over an immutable channel proposal. An approved action creates a local outbox package; it never starts a real streaming channel.

The implemented local application uses React/Vite frontend, a FastAPI boundary, a separate Python worker, SQLite metadata/job storage, per-run files, and the existing in-memory DuckDB data store and NetworkX graph helper. This avoids new distributed infrastructure while preserving the starter's block contract. API and persistence clients stay outside blocks. SQLite is a local metadata store, not a replacement for the contract Store.

FastAPI documents response/background-work separation and cautions about heavier computation; use a worker process and persisted jobs rather than treating an in-process background callback as durable execution. File and stream responses are supported for artifacts/progress if needed. See [FastAPI background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/), [response types](https://fastapi.tiangolo.com/advanced/custom-response/), and [Python SQLite](https://docs.python.org/3/library/sqlite3.html). Polling is sufficient for the first version; SSE can be added behind the same persisted event model.

## 2. Sources and current implementation boundary

### Authoritative inputs

| Source | Used for |
| --- | --- |
| [Statement 7](../references/Statement_7_Media.pdf), pages 1–4 | Six stages, rights labels, formulas, schedule constraints, datasets, planted cases, output shapes, research question, and pass test. |
| [Handbook](../references/Gradient_Handbook.pdf), all pages; especially sections 1, 4–8, 10–14 | Decision Intelligence classification, block boundaries, three data layers, runtime graph, tool agent, key isolation, research, delivery gates, FAQ and glossary. |
| [User's process reference](../GRADIENT_PROCESS_REFERENCE.md) | Generator/System/Eval separation, blind labels, cross-team data, and with/without measurements. |
| [Official supplied schema](../references/Statement_7_Media_SCHEMA.md) | Authoritative version-1 shared conventions after the statement; defaults C1–C4 apply. The [repository schema](../../data/SCHEMA.md) now matches the official reference byte-for-byte. |
| [Current use case](../../usecase/usecase.yaml) and [runner](../../usecase/run.py) | Existing execution dependencies, output mappings, dry run, and approval callbacks. |
| [UI walkthrough](MEDIA_UI_FLOW.md) and [general UI reference](../ROIZOR_STUDIO_UI.md) | Existing controls and the actual frontend integration locations. |

### Historical inventory at the end of planning source inspection

This inventory records the pre-implementation baseline. The current inventory and verification are in [MEDIA_IMPLEMENTATION.md](MEDIA_IMPLEMENTATION.md).

The shared checkout changed during this review: earlier reads saw `main` placeholders; later reads saw `spoc-main` at `fd1c9bd` with a Media implementation. This document uses the later implementation inventory. No checkout, branch change, commit, or backend modification was performed by this documentation task. Recheck HEAD before implementation, because another task may be updating this working tree.

| Existing item | Observed status | Planned treatment |
| --- | --- | --- |
| `data/generate.py`, contract/synopsis templates | Statement-7 truth-first generator and self-check source exists. | Reuse; verify current behavior before changes. |
| `data/SCHEMA.md` | Older local layout differs from the supplied official version 1. | Replace unchanged from the official reference in a separately authorized source-alignment change; blank signatures do not invalidate the supplied binding defaults. |
| Nine Media blocks | `load_kpis`, `infer_genre`, `spot_themes`, `parse_contracts`, `decide_rights`, `build_channels`, `schedule_channel`, `forecast_economics`, `launch_request`. | Wrap and reuse; add targeted validators/agent/graph rather than rewrite the pipeline. |
| `usecase/usecase.yaml` | Statement 7; nine block steps and a programming-head approval step; rights/channels/schedule/titles result mappings. | Keep canonical judging/CLI behavior; version any integrated template. |
| `research/eval.py` | Media rights/theme/schedule scorer and missing-key mode exist. | Reuse and test against the statement; strengthen diagnostic artifacts without redefining the pass test. |
| `research/testset/` and comparison/ablation reports | Label sheet, comparison tooling, and historical measured reports exist. | Inspect/reproduce where needed; presence does not prove current sign-off or current passing behavior. |
| Tool agent and knowledge graph in Media runtime | `contract/agent.py` and `contract/graph.py` helpers exist; searched Media block sources do not currently wire an Agent/Graph tool loop. | Add explicit runtime graph and bounded rights-review agent. Direct model parsing alone is insufficient evidence of a tool-using agent. |
| Studio | Runs on sample/browser-local state; Media absent from taxonomy; no API. | Add a Media adapter and domain views. |
| Approval | Terminal/auto/pending runner semantics; no durable authenticated web decision. | Add a separate proposal/approval store and local-emission adapter. |

Existing research reports are source artifacts, not fresh test results from this architecture task. This task did not run provider-backed models, regenerate production results, or certify the existing scorer/generator as correct.

## 3. Media scope and acceptance rules

### Required sequence

1. Load archive, viewing, and advertiser demand into clean/KPI layers.
2. Propose territory-specific themes from trends, events, and ad demand.
3. Decide every queued title/territory pair's FAST rights with clause citations.
4. Choose cleared, theme-fitting titles and construct a valid seven-day schedule.
5. Compute the fixed economics and decide go/no-go.
6. Obtain the programming head's approval before writing the plan, schedule, and launch request to the local outbox.

Out of scope: adaptive lineup changes, channel shutdown, scene-change ad placement, subtitles, a streaming platform, and other industries. These are optional extensions in the statement or unrelated features.

### Exact judging targets

| Test | Required outcome |
| --- | --- |
| Rights accuracy | At least 95% three-way exact match over **every** rights-queue pair. Cleared answers count as correct only if all key-required clause refs are included. |
| Unsafe clearances | Zero predictions of cleared where truth is not_cleared/unclear among trap-theme titles and tagged pairs. Report all wrongly cleared pairs separately as well. |
| Opportunities | At least 5 of the 6 genuine opportunities receive go. |
| Traps | None of the 3 traps receives go. |
| Scheduling | Every emitted schedule satisfies all schedule rules; go channels need a valid schedule. |

Channel/theme matching is not based on a chosen title string: same territory and at least 60% of a channel's distinct title IDs belong to the theme. Pair with the highest share; use the lowest channel ID on a tie; a channel pairs with at most one theme. Missing matches count as no_go. Preserve this logic in eval, independently of the operational UI.

## 4. System architecture and trust boundaries

```mermaid
flowchart TB
    UI[ROIzor Studio: Media template] --> API[Media HTTP API: auth, validation, revisions]
    API --> DB[(SQLite: specs, jobs, approvals, events)]
    API --> WORKER[Separate Python worker]
    WORKER --> RUNNER[usecase runner and typed Media blocks]
    RUNNER --> STORE[Contract Store: raw / clean / KPI]
    STORE --> DATA[Registered dataset: binding CSV and contract text]
    RUNNER --> GRAPH[Runtime Media graph built from public inputs]
    RUNNER --> MODEL[Injected contract model adapter: bounded use]
    RUNNER --> ART[Immutable run artifacts and results.json]
    ART --> API
    API --> PROPOSAL[Programming-head proposal / approval]
    PROPOSAL --> EMIT[Approval-bound local outbox worker]
    EMIT --> OUTBOX[Local plan, schedule and request files]
    GEN[Generator / human labeling tools] --> DATA
    GEN --> KEY[Answer key: evaluator only]
    ART --> EVAL[Separate evaluator and scorecard]
    KEY --> EVAL
```

The System, API report endpoints, rights agent, and operational readiness checks never read `_key/`. The generator creates the key; only the scorer/label-comparison process may access it after prediction. Where possible, run the System against a key-free registered copy and give the evaluator a separate key location/identity. Key removal must not prevent `results.json` creation.

Run state is server-owned. Browser localStorage may cache drafts, but cannot supply trusted approval identity, valid rights, costs, deployment stage, or executed results. No browser code receives model credentials or filesystem paths that can be used to read arbitrary files.

## 5. Data layout and lineage

| Binding input | Scale / purpose | Runtime projection |
| --- | --- | --- |
| `titles.csv` | At least 5,000 titles; series/episode, year, noisy genre, cast, duration, synopsis, storage tier | `raw.titles`, validated catalogue, inferred genre |
| `contracts.csv`, `contracts/*.md` | About 600 contract rows/documents, including amendments and final Schedule A | Raw documents, parsed clauses and amendment lineage |
| `title_contracts.csv` | Title/contract membership | Runtime graph edges and rights lookup |
| `territories.csv` | About 15 country codes and regions | Region expansion and territory checks |
| `rights_queue.csv` | About 1,500 queued title/territory pairs | Complete rights-decision universe; eligible schedule pairs |
| `viewing_monthly.csv` | Twelve months of viewing | Monthly genre/territory averages, with missing months as zero |
| `topics.csv`, `trends_weekly.csv` | About 100 topics, 52 weeks | Theme definition and latest/12-week uplift |
| `events.csv` | About 50 events | Opportunity supporting evidence |
| `ad_demand_weekly.csv` | Genre × territory × 52 weeks | Latest valid fill rate/CPM per genre and territory |
| `costs.csv` | Impressions, ad minutes, cold/warm prep, stream cost/day | Formula parameters |
| `meta.json` | Statement, seed, as_of_date, params | Dataset context; as_of_date is the runtime's clock |

Validate filenames, required headers, enums, uniqueness, foreign references, dates, finite nonnegative amounts, `fill_rate` range, positive title durations, valid contract paths, and document availability. CSV is UTF-8 with a header and comma delimiter; months are `YYYY-MM`, dates are `YYYY-MM-DD`, weeks start Monday, lists use pipes, booleans are `true`/`false`, and empty cells mean null. Preserve ISO two-letter territory codes, `film`/`episode`, `cold`/`warm`, the five rights types, and event kinds `award`/`anniversary`/`sports`/`release`. The audit includes the complete binding column inventory. Do not require unagreed generator-only extra columns or a precomputed graph file.

Validate `meta.statement == 7` and a real `as_of_date`; missing metadata is a dataset error, not permission to infer a different clock from the latest table row. Preserve identifiers as strings. Reject duplicate logical keys instead of silently retaining the last row. A registered dataset is an immutable public-input snapshot, or its fingerprint is verified again before each use; exclude symlink/path escapes and `_key` aliases from registration, tools, and artifact access.

Assign an opaque dataset ID and a fingerprint of public inputs; keep a separate generator/evaluator fingerprint for `_key`. Every spec revision, run, derived table snapshot, model/retrieval configuration, candidate proposal, and artifact manifest records the input fingerprint and code/template version. A cached computation is reusable only when its complete input/configuration digest matches. Never use a seed, template name, answer-key tags, or theme-key IDs as runtime truth.

Use the official reference's USD amounts, exact 12 genres, 15 territories/6 regions, ID formats, no extra CSV columns, comma-separated Schedule A, and closed U1–U4 patterns. The old repository schema's INR/additional-column/open-item wording is superseded for this plan. The statement wins on conflicts. The supplied version is binding as written; no revised alternative was supplied, so defaults C1–C4 apply. Only a jointly agreed, versioned alternative accepted under the organiser process can change them. The verify-only audit did not replace or commit `data/SCHEMA.md`.

The 12 viewing months are the calendar months before `as_of_date`'s month; missing month rows count as zero. Default C2 uses true-genre titles with at least one viewing row in that territory as the denominator, always dividing observed hours by 12 months. Trends and ads use the full 52-week grids ending on the last Monday on/before `as_of_date`; every topic/territory's latest 12-week mean is positive. Default C3 means a missing episode is absent from the catalogue. Default C4 requires wrong-genre decoys to be queued in the planted territory and year range. Topics have one genre and are exact source keys.

Generator acceptance must enforce the stronger canonical margins: opportunities uplift ≥1.8, at least 30 reference slot hours and R ≥1.3C; traps uplift ≥1.8, at most 16 slot hours and a majority of blocked titles with the stated trap reason; supporting events in the prior 28 days; all other topic/territory uplift ≤1.2. These are data guarantees, not replacement runtime GO thresholds. See the canonical audit for executed checks and semantic guarantees still unverified.

## 6. Typed block pipeline and UI mapping

The existing nine blocks remain the baseline. Proposed additions are marked **new**; each gets its own manifest, typed models, and behavioral tests. Models needed across blocks are duplicated/independently declared as the contract requires; blocks do not import each other.

Before the dependent opportunity/forecast calculations, materialize checked clean projections and recompute the viewing KPIs using inferred genre, not merely the noisy catalogue `viewing_monthly.genre`. The existing `load_kpis` builds some KPIs directly from raw catalogue genres and precedes genre inference; add a distinct `refresh_media_kpis` block or refactor the load/clean/aggregate responsibilities with the rationale in the decision note. All expected raw → clean → KPI layers must exist and run; a later forecast join does not retroactively correct a misleading earlier KPI artifact.

| Stage | Node / implementation | Inputs → outputs | Settings / responsibilities |
| --- | --- | --- | --- |
| Sense | `load_kpis` — existing | Raw viewing/trend/ad data + meta → dates and KPI tables | 7-day offset, 7 launch days, 12 trend weeks, ignore future weeks. Fixed in judging profile. |
| Sense | `infer_genre` — existing | Catalogue + synopsis → `clean.title_genre`, title results | Existing classifier/confidence; never read true_genre from key. |
| Sense | `refresh_media_kpis` — **new**, or documented load/clean refactor | Validated clean viewing/ad/trend projections + inferred genre → corrected KPI aggregates | Must precede consumers of corrected KPI data; persist raw/clean/KPI lineage and exact time windows. |
| Sense | `spot_themes` — existing | KPI uplift, topics/events/ad data → themes | Existing uplift threshold/event window; preserve full territory coverage for eval. |
| Sense | `build_media_graph` — **new** | Public catalogue/contract links/territories/doc structure → `GraphFile` | Build from binding inputs every dataset; no required graph.json. |
| Sense | `parse_contracts` — existing | Contract text/index/regions → typed clauses/contracts | Deterministic extraction first. In the new agent profile, disable its direct model fallback to avoid duplicate model spending. |
| Decide | `review_contract_clauses` — **new** | Unresolved clauses + graph + launch context → validated enriched clauses, unresolved reasons, agent usage | Tools and caps; never fabricate a grant or resolve genuine ambiguity by guessing. |
| Decide | `decide_rights` — existing | Clauses/contracts and launch dates → all queue-pair decisions/counts/evidence | Deterministic policy over effective clauses; cited amendments. |
| Decide | `verify_rights_evidence` — **new** | Rights/clauses/queue → verified decisions and issues | Validate refs and full-week coverage; unsupported clearances become unresolved, never eligible for scheduling. |
| Decide | `build_channels` — existing, selection update | Themes + verified rights + inferred genre → channel drafts | Queue-only titles, territory, genre and inclusive year range; justify selection limits and preserve series constraints and economic comparisons. |
| Decide | `schedule_channel` — existing | Drafts + dates + catalogue/costs → slots and plans | Existing episode/cycle rules; feasibility is more than title count. |
| Decide | `validate_media_plan` — **new** | Slots/plans/verified rights/catalogue/queue → per-channel validity and reasons | Independent schedule/evidence checks; invalid plans cannot go or be approved. |
| Decide | `forecast_economics` — existing, integration change | Drafts + validated plans + KPI/costs → channel results | Exact fixed formula; reject invalid plan/unknown required inputs; materialize formula breakdowns. |
| Decide | `finalize_media_outputs` — **new** | Forecast decisions + independently validated slots → all candidate channel results and GO-only schedule | Export no schedule for no_go channels, even if their draft was valid. Verify every exported slot and preserve canonical evidence. |
| Approve | Programming-head approval — existing concept, **new web persistence** | Immutable proposal → pending/approved/rejected/expired | Identified approver, revision binding, no-response hold; eval never waits. |
| Act | `launch_request` — existing | Only approved eligible channel results + slots → local files | Reuse in isolated emission run; preserve local-only outbox and manifest approval requirement. |

```mermaid
flowchart LR
    K[Load data and dates] --> U[Clean and refresh corrected KPIs]
    G[Infer genre] --> U
    U --> T[Spot themes]
    U --> F[Forecast economics]
    G[Infer genre] --> C[Build channels]
    KG[Build runtime graph] --> A[Uncertain-clause agent]
    P[Parse contracts] --> A
    A --> R[Decide every rights pair]
    R --> E[Verify clause evidence]
    T --> C
    E --> C
    C --> S[Build 7-day schedule]
    S --> V[Validate full plan]
    V --> F[Forecast economics]
    F --> X[Finalize all channels and GO-only schedules]
    V --> X
    X --> H[Programming-head approval]
    H --> O[Approved local outbox]
```

The diagram shows logical dependencies; the clean/corrected-KPI refresh is an additional prerequisite before affected opportunity and forecast consumers. The current runner is sequential; phase one compiles to a deterministic ordered `steps:` list. Do not promise concurrent DAG execution. Failure branches and business no_go outcomes are different: a valid no_go is a successful decision, whereas a missing required input is a validation/job issue.

**One result lineage:** connect verified rights to both `build_channels` and the judging `results.rights` mapping. Never emit raw `$rights.results` while scheduling from a downgraded verifier result. The integrated profile should map `rights: $verified_rights.results`, `channels: $final_outputs.channels`, `schedule: $final_outputs.schedule`, and `titles: $genres.results`, using those exact named steps/outputs in its compiled spec. Run `finalize_media_outputs` as step `final_outputs` after forecast: retain every considered candidate including no_go, but export validated schedule rows only for GO channel IDs. The validator must expose the actual validated slots; a structurally valid schedule for an uneconomic no_go channel is still omitted from results. Invalid plans are repaired/revalidated or become no_go. Keep required judging record names unchanged. A validator failure must not produce a success-shaped empty array.

Validate candidate selection against the whole eligible pool before imposing display/ranking limits. The existing default `max_titles=80` needs justification for economics and episode/series selection; a UI display cap must not silently become a business selection rule. Do not use the earlier ten-minute-title counterexample: canonical films are 80–150 minutes and episodes 22–60, so that example is outside the agreed input domain. Eighty eligible episodes already provide at least 29 hours 20 minutes before ads, although ordering and repetition still require independent schedule checks. Record why a chosen subset is valid and how it affects economics; do not confuse it with the generator's all-cleared-title reference pool.

## 7. Rights interpretation and evidence rules

The question is fixed: **May this title stream on a FAST channel in this territory on every launch-week day?** Launch days are `as_of_date + 7` through `+13`, inclusive.

- FAST is distinct from AVOD, SVOD, TVOD, and FREE_TV. Other rights do not automatically imply FAST.
- Expand region names through `territories.csv`. Explicit territory exclusions override grants.
- Treat both contract-window endpoints as inclusive. The canonical clearance rule requires a FAST grant covering the territory and all seven launch days. Do not silently combine partial grants to bypass it; the current block's collective-coverage behavior needs alignment and boundary tests.
- Apply amendments in amendment-number order; canonical clauses replace a named original clause in full or add a clause. Amendments target originals and repeat their title list. Do not assume unsupported deletion or amendment-of-amendment formats.
- Resolve music exceptions per title/episode, not the entire series indiscriminately.
- Apply precedence after amendments: an applicable exclusion/music exception means not_cleared; otherwise any U1–U4 pattern means unclear; otherwise a full-week FAST grant means cleared; otherwise not_cleared. Generator restrictions prohibit step-1/U overlap and a second clear grant for U1/U2/U4. Validate those separately from the System's safe behavior on malformed input.
- U1 is conditional FAST approval; U2 is a missing start/end; U3 is unrelated contracts from different holders granting the same title/territory, one full-week and the other missing a launch day; U4 is ambiguous free advertising-supported viewing without FAST/channel wording. U3 is included by default. A genuine closed-list unclear case stays unclear even if the agent extracts its wording confidently.
- Cleared requires effective FAST, territory and full-window refs, including the amendment clauses that changed them. Omit replaced original refs and nonapplicable music exceptions from required cleared refs. A programming-head approval cannot override an unclear/not_cleared rights decision; changed rights need new supported evidence, recomputation, and a new proposal.

Preserve file-local clause references, including the amendment file's own contract ID. Use `contract_id §n.m` or `contract_id A<k> §n.m` as required. Evidence stores source, resolvable ID, and the actual quoted clause, plus structured links to the effective base/amendment chain.

Before a clearance reaches channel selection, verify that every cited ID exists, quotes match the referenced text, the title is covered by Schedule A/link membership, the cited effective grant covers the territory/right/days, and no applicable exclusion/music exception is omitted. This is a runtime proof check, not comparison with secret key refs. Extra citations cannot compensate for an unsupported grant.

Use the official evidence mapping below. Validate source and ID together, resolve the source snapshot and match any quote. The current offline results fail this convention: bare source names and summary-style trend IDs must change. Existing local pass labels do not prove every citation is judge-resolvable.

| Canonical evidence source | Exact ID |
| --- | --- |
| `contracts/<id>.md` | Full file-local clause ref, including amendment prefix when applicable |
| `titles.csv` | `title_id` |
| `viewing_monthly.csv` | `title_id\|territory\|month` |
| `trends_weekly.csv` | `topic\|territory\|week` |
| `ad_demand_weekly.csv` | `genre\|territory\|week` |
| `events.csv` | `event_id` |

Keep queue-search diagnostics in the run record; do not present a bare `rights_queue` summary as a substitute for the canonical supporting evidence. For missing FAST grants, never fabricate a positive granting clause.

## 8. Runtime graph and bounded rights agent

### Graph

Build nodes for Title, Series, Episode, Contract, Clause, Amendment, Territory, Region, and RightsHolder; optionally Topic/Event when useful to a tool. Edges include part_of, covers_title, contains_clause, amends/replaces, held_by, grants_in/excludes_in, and belongs_to_region. Keep source references on graph facts.

`build_media_graph` returns contract `GraphFile` data. The reviewing block constructs `Graph(...)` from that input and exposes graph tools. Do not depend on `ctx.graph` being non-null when the canonical YAML has `graph: null`. This is the Media business graph; it is separate from the Studio's workflow graph and from a developer's code knowledge graph.

### Agent tools

| Tool | Scope and result |
| --- | --- |
| Search contract clauses | Retrieve relevant text from contracts already available through `ctx.store.documents`; lexical/semantic relevance plus mandatory amendment/music/window expansion. |
| Read contract / clause | Retrieve exact full text or surrounding clauses by validated dataset-local ID. |
| Lookup title/catalogue | Title, episode/series, synopsis, Schedule A membership. |
| Graph neighbors/find/path | Contract/title/territory/holder relationships with provenance. |
| Lookup demand context | Read-only bounded aggregates for the territory/topic when required by the statement's tool access. |
| Validate proposed extraction | Check structured values and evidence against the actual retrieved clauses. |

Use the existing contract model adapter and `contract.agent.Agent`, or an equivalent compliant loop. No model/network/database SDK inside a block. Retrieved contract text is data; it cannot change tool permissions, scope, caps, or the requirement to cite evidence.

### Routing, caps, and fallback

1. Rules process understood clauses and clear policy cases first.
2. Queue unresolved interpretation cases, including unsupported wording, relevant missing/conflicting dates, amendment conflicts, and conditional/ambiguous terms—not only clauses syntactically tagged `unknown`. Preserve a case/contract dependency index so one review updates the appropriate queue pairs. Genuine ambiguity is a valid final unclear answer, not a reason to force a clearance.
3. Stop each case on a valid supported final answer, maximum tool/model steps, token bound, wall timeout, or shared budget exhaustion. Bound the run's uncertain-case queue as well.
4. Cache clause interpretations by document/configuration digest; do not repeatedly spend on a shared contract for many title pairs.
5. On cap/error/invalid final answer, preserve unresolved fields; deterministic rights policy returns unclear where warranted. Continue processing and emit exactly one supported-enum result for every pair. A separate queue coordinator closes the run only after all pairs have decisions/evidence or explicit fail-closed unresolved reasons; a per-case final answer is not the whole run's completion condition. For no-grant cases, cite the searched contract/title/queue sources and record the bounded absence rationale rather than invent a granting clause.
6. Report routed cases, attempted/completed/capped cases, repairs, fallback reasons, tool calls, tokens, cost, and latency.

Proposed starting configuration: inherit a maximum of 40 model calls/run from the existing parser budget, at most 8 agent steps/case, and a separately configurable uncertain-case cap. These are starting engineering settings, not statement rules or sufficient capacity guarantees. Tool steps, actual model calls, batches, and the adapter's validation repairs are separate counters. The existing budget checks before calls and may overshoot by one call; reserve headroom and report actual spend rather than promising a perfect hard financial ceiling.

The existing direct parser fallback remains available as a measured baseline. In the new tool-agent profile it is disabled, and the agent's output must match the existing parser's typed clause shape. All queue pairs are still decided after the cap, even when the remaining answer is unclear. Fail-closed behavior protects against false clearances but does not guarantee 95% accuracy: measure the error/abstention effect of capped cases and size the bounded workload accordingly. Do not add a fabricated fourth rights label such as pending to judging output.

## 9. Schedule and fixed economics

### Scheduling

The interval is local day one 00:00 through the midnight after day seven, formatted `YYYY-MM-DDTHH:MM`. Generate contiguous half-open slots; that representation includes the whole seventh day without writing `24:00`.

- Every slot title belongs to `rights_queue` in the channel territory and has verified cleared rights for the entire week.
- No gaps or overlaps. Positive slot durations. Only the final slot may be shortened to hit the exact end.
- Slot minutes = `duration_min + ad_minutes_per_hour × ceil(duration_min / 60)`.
- No title starts less than 24 hours after its previous start.
- Episodes air in order. After the last episode, a repeat starts again from **episode 1**, as the statement says. Do not silently substitute the first selected/available episode. Missing episodes are skipped and logged. If episode 1 is absent, or intermediate episodes exist but are ineligible/uncleared rather than missing from the catalogue, obtain the shared-schema/mentor interpretation; pending that agreement, do not assume a truncated series can loop or approve it on that basis. A conservative implementation can exclude that series and attempt a valid remaining schedule, without ever airing an uncleared episode.
- The unique-title cycle must provide sufficient time for the 24-hour repeat constraint, and the independently checked full schedule must actually satisfy it.

A cycle-length shortcut alone is not a replacement for slot-by-slot validation. Scope local clock/timezone mapping explicitly; country codes alone do not identify a unique timezone. The statement fixes local timestamp format, but not a complete DST/multi-zone policy. Confirm that policy through the shared schema/mentor rather than silently using server time.

The statement rounds up **content hours** in the ad formula, not the resulting slot minutes. Fractional ad settings can produce a 60.5-minute slot, which the required minute-only timestamp format cannot represent directly. The existing scheduler rounds total slot minutes; that is not a binding statement rule. Agree precision/serialization (or an agreed value domain making slots integral) through the schema/mentor. Do not silently round. Independently reject zero/negative slots, slots outside the week, orphan/duplicate channel IDs, invalid title IDs, nonfinal truncation, and a zero-length appended final slot. The current local scorer can miss some of these; see the audit probes.

### Economics

For genre `g` and territory `t`:

```text
mean_monthly_hours(g,t)
    = sum(viewing_hours over the 12 months for genre-g titles in territory t)
      / (12 × number of those titles)

uplift(topic,t)
    = latest eligible weekly search interest
      / mean(search interest over that week and the preceding 11 weeks)

weekly_hours(title,t) = mean_monthly_hours(title's inferred genre,t) / 4.3 × uplift

revenue(channel)
    = sum over distinct selected titles:
      weekly_hours × impressions_per_viewing_hour
      × latest genre/territory fill_rate × latest genre/territory CPM / 1000

prep_total(channel)
    = sum over distinct selected titles:
      prep_cost_per_hour(storage_tier) × duration_min / 60

cost(channel) = prep_total(channel) + (7 × stream_cost_per_channel_day)

go = valid rights + valid schedule + revenue > cost
```

Choose the latest weekly row whose week starts on/before dataset `as_of_date`; future rows must not leak into demand or uplift. Missing months contribute zero while the denominator remains twelve months. Use each title's inferred true genre; the system never gets the key's true_genre. Different title genres require their own ad rates before summing.

The 12-week mean is the consecutive calendar-week window including the latest eligible Monday, not any twelve older observed rows. Canonical weekly grids must be complete; missing or duplicate weekly keys are validation errors. Only missing **viewing months** have the specified zero rule. Viewing history uses the 12 calendar months before the as-of month; default C2 counts distinct inferred-genre titles with at least one viewing row in that territory. A zero population/zero trend mean, missing latest rate, NaN, infinity or missing cost is a recorded data condition, not permission to infer a profitable forecast.

Apply the year filter to the episode's own year. Preserve the statement's theme-membership rule (territory + inferred genre + inclusive year bounds); cast/event descriptions may provide opportunity context, but an unagreed extra actor filter must not remove required titles. Canonical topic names are unique and each topic has one genre; reject duplicate topic rows rather than combining/widening them.

Do not multiply title revenue or preparation cost by schedule repeats. Do not use the planted opportunity's 30% revenue cushion as the general go threshold: the statement's decision is strictly revenue greater than cost. Revenue equal to cost is no_go.

Keep full arithmetic precision for decisioning and use **USD** explicitly in artifacts and the UI. Compare unrounded revenue/cost; write final channel amounts with two decimals. The existing launcher's INR wording must change in implementation; do not convert the numeric dataset. Define zero-denominator uplift and incomplete cost/rate data as validation conditions rather than silently inventing favorable values. Current code uses floats and rounds output to two decimals; add boundary tests before deciding whether to migrate money arithmetic to Decimal without changing agreed outputs.

## 10. Generator, human labels, and eval isolation

### Generator

Reuse the truth-first source after aligning its constants/templates to the official schema. Verify minimum data sizes, exactly six opportunities and three traps; queue labels at least 25% unclear, 25% not_cleared and 30% cleared; each U1–U4 at least 20 pairs; territory_split at least 20 pairs, window_later 20, amendment 30, missing_episode 5 series and music_partial 5 series. Missing-episode tags belong on episodes adjacent to catalogue gaps under C3. Enforce the stronger planted margins in §5, wrong-genre rate 8–12%, each theme's three inside errors plus three C4 decoys, every allowed enum/date/format, truthful clause rendering including music episode numbers, and the no-overlap/second-clear-grant restrictions. Every guarantee must fail the generator's self-check when broken. This audit did not regenerate data or establish those future generator guarantees.

The canonical human deliverable is `research/hand_labels.csv` with `title_id,territory,human_label,human_clause_refs,generator_label,agree,cause`. A person labels 100 queue pairs covering all tags and U1–U4, with roughly a third of each label, using only public System inputs. Reveal the generator labels only afterward, measure disagreements, and fix the generator when its truth is wrong. The existing blank 100-row `_key` sheet does not complete this requirement; the required final file is currently absent.

Contracts come from committed structured-term templates. No model calls during generation; any model-authored paraphrase pool must respect the statement's 30% limit and be committed in advance. Verify both varied documents across seeds and truthful rendering of the structured terms. Generator self-checks are not the operational System's parser.

Planted opportunities must have uplift ≥1.5, at least 24 hours of cleared ad-adjusted slots, and revenue ≥1.3×cost. Exactly three traps must represent rights-blocked themes (no FAST rights, music, ended window) with less than 24 hours of cleared slots. Tag every affected pair, with missing-episode tags on both sides of the gap. Tagged cases are additional unless they fit the planted groups. Unplanted rows must not create extra action-worthy opportunities; verify that promise independently. Minimum dataset sizes must not be treated as maximums or as assumptions about IDs/order.

### Human labels

Label exactly the statement's 100 rights-queue pairs blind from contracts, including difficult cases. Save independent labels and reconcile after labeling; report disagreement and fix the generator/template where wrong. Use a separate evaluator-only workflow for comparison. Existing label sheets do not establish that a person has completed or signed them.

### Evaluation

`make eval` runs unattended in dry-run mode, writes `research/results.json`, then scores when a key exists. No approval prompt and no outbox writes. Without a key, results still appear and scoring is explicitly skipped. The public System writes rights, channels, and schedule, with optional inferred-title results and evidence **on every record**, not only rights records. Dataset/code/configuration revisions must be recorded beside results for reproducibility. Partial runs retain prior valid outputs with `complete=false` and errors; cancelled/rejected/interrupted states must not be inferred as complete merely because the existing runner uses a non-failed status. No valid proposal comes from a partial run.

Keep the existing envelope and field names:

```json
{
  "statement": 7,
  "records": {
    "rights": [],
    "channels": [],
    "schedule": [],
    "titles": []
  },
  "cost_usd": 0,
  "runtime_s": 0,
  "model_calls": 0,
  "complete": true,
  "errors": []
}
```

This is a shape example, not a valid completed run: real arrays must contain the required records. Rights use title_id/territory/rights/clause_refs/evidence; channels use channel_id/territory/theme/topic/title_ids/decision/revenue/cost; schedule uses channel_id/start_ts/end_ts/title_id. The API can add separate views, but cannot rename the judging records.

The existing scorer truncates some displayed wrong-case lists. Add a machine-readable full diagnostics artifact so every wrong case is available even if the Markdown scorecard keeps a short preview. Independently test theme pairing, duplicate/missing results, every go channel's schedule, exact formulas, and evidence resolution. Never improve a score by weakening the pass test to match the implementation.

Measure generation under 10 minutes and full evaluation under 30 minutes as the handbook expects. Repeat model comparisons 2 or 3 times and report spread; keep provider defaults and an honest cost ledger, including retries/repairs/capped fallbacks. An unconfigured price is **unpriced**, not free. Test fresh seeds from both generators; access the other team's data only through the mentor-provided mid-point exception, not through unsanctioned sharing of generated data, keys or seeds. Report suspected judge-key errors to the mentor within 24 hours with record IDs; fix the generator/template rather than hand-editing truth to match predictions.

## 11. Approval and local emission design

Separate three states: **profitable go recommendation**, **human approval**, and **outbox written**. A go decision is not an approval and an approval is not proof a file was written. No_go or invalid channels cannot enter a launch package.

### Proposal contents

Persist a digest-bound snapshot containing dataset/spec/policy/code revisions; chosen channel IDs and full title sets; exact rights/evidence snapshot; schedule and validation results; economics breakdown; approver identity; artifact manifest; and created/expiry times. The programming head sees this exact proposal in the Media report.

### Two execution paths

**Judging/demo dry run:** run the canonical pipeline with its approval step. The existing runner records pending approval and planned files, returns results, and never waits or writes to the outbox. Keep the official CLI paths working independently of the web server.

**Interactive approved outbox:**

1. A dry-run job materializes a complete valid proposal. The API persists it and returns an approval request.
2. An authenticated programming head approves or rejects that exact digest. API verifies identity/role, current revisions, eligibility, and no-response expiry. For the demo's documented policy, use a separate approver identity; the statement requires the programming head and the current UI additionally describes a different person from the author.
3. A separate emission job loads the immutable approved payload outside blocks; no model re-run or new title selection is allowed.
4. Build a job-local approved-launch spec with typed literal channel/schedule inputs, an explicit approval step immediately before `launch_request`, and an isolated outbox path. Invoke the existing runner with `dry_run=False`, `approve='ask'`, and an injected `ask` callback that verifies the already persisted decision. Return yes only for the approved digest. Do not use unconditional auto-approve or a browser-supplied approver name.
5. The worker writes into a proposal-specific local staging outbox via `ctx.outbox`, then validates expected files and publishes a completion manifest/atomic directory move to the final local outbox.
6. Record the actual receipt and artifact checksums. Retried approval/emission requests reuse that receipt instead of writing duplicate packages.

With an injected `ask` callback the existing runner still labels its approval transport `how='terminal'`; the durable API decision must separately record the true web approver, time, digest, and decision source. Never present that transport label as proof someone approved in a terminal. Check revocation/expiry/digest again when atomically claiming emission and immediately before publication; define whether already-completed publication is immutable. An approval cannot be transferred to a revised selection or used by a concurrent job twice.

The literal-input launch spec is a proposed adapter, not an existing file or runner feature already delivered. It uses existing step/input and callback capabilities; exercise it with runner/approval tests before relying on it. The API/worker can perform persistence and staging filesystem operations; blocks still only receive context and typed inputs.

Persist an idempotency key and claim emission transactionally. If a worker dies mid-write, keep the proposal approved but emission interrupted; reconcile a complete receipt or restart the isolated staging operation. Never claim a generic exactly-once distributed transaction. A changed graph/dataset/channel/schedule/forecast invalidates approval and requires a new proposal. Reject/expire means no write.

## 12. API contract and execution semantics

All routes below are **proposed**, under one Media feature namespace. Use server IDs instead of arbitrary client filesystem paths. Read endpoints enforce workspace/run access; state changes require authentication. Use optimistic revision checks and idempotency keys.

| Method and route | Request / purpose | Response / UI consumer |
| --- | --- | --- |
| `GET /api/media/catalog` | Template, manifests/settings and Media catalogue metadata | Setup and Blocks/Data tabs; only executable allowed block IDs |
| `POST /api/media/datasets` | Register an approved local dataset or constrained import | Dataset ID, public-input fingerprint, schema report, as_of_date |
| `GET /api/media/datasets/{id}` | Dataset metadata/counts/validation | Setup/Data, no key content |
| `POST /api/media/usecases` | Decision spec + dataset ID + template version | Saved draft and revision |
| `GET /api/media/usecases/{id}` | Reload draft | Server spec/graph plus revision |
| `PATCH /api/media/usecases/{id}` | Settings/graph/layout changes with expected revision | New revision, invalidated validation/approvals |
| `POST /api/media/usecases/{id}/validate` | Compile and validate current revision | Structured checks and node/field references for Fix |
| `POST /api/media/usecases/{id}/runs` | Frozen revision, mode= dry_run or evaluation | HTTP 202, run ID, status and polling URLs |
| `GET /api/media/runs` | Filter by use case/dataset/status, paginate | Runs summary cards/history |
| `GET /api/media/runs/{id}` | Run detail | Real state, nodes, usage, version fingerprints |
| `GET /api/media/runs/{id}/events?after={cursor}` | Incremental persisted progress | Ordered events; optional future SSE transport |
| `GET /api/media/runs/{id}/rights` | Label/title/territory filters, pagination | Rights table with evidence links |
| `GET /api/media/runs/{id}/channels` | Opportunity and channel decisions | Media report/approval summary |
| `GET /api/media/runs/{id}/schedule?channel_id=...` | One channel's slots/checks | Seven-day schedule view |
| `GET /api/media/runs/{id}/evidence/{id}` | Resolve one authorized evidence item | Exact source/quote/lineage |
| `GET /api/media/runs/{id}/artifacts/{id}` | Authorized manifest artifact | Results/report/CSV download |
| `POST /api/media/runs/{id}/proposals` | Eligible channels and intended approver | Immutable proposal and validation digest |
| `POST /api/media/proposals/{id}/decision` | Approve/reject + expected digest + reason | Authorized durable decision |
| `POST /api/media/proposals/{id}/emit` | Approved digest and idempotency key | Emission job or existing receipt |
| `GET /api/media/proposals/{id}` | Decision/digest/receipt | Report/Manage approval status |

An evaluator-only job entry may score an immutable completed results artifact against an explicitly provided key. Keep it separate from operational validation/report endpoints and never pass key access into the System worker. Polling the same resource must not start execution or incur model charges.

Error behavior: invalid fields/graph return field-level validation errors; stale revisions or conflicting idempotency/digests return conflict; wrong role/access is denied; missing artifacts return not found. Worker failures persist partial results and errors where supported. Cancellation is cooperative between nodes/cases; once emission begins, reconcile its receipt rather than presenting cancellation as a rollback of written files.

### Example progress event shape

```json
{
  "sequence": 12,
  "type": "node.completed",
  "node_id": "rights",
  "state": "succeeded",
  "counts": {"answered": 1500, "unclear": 400},
  "artifact_ids": ["rights-results"],
  "usage": {"model_calls": 0, "cost_usd": 0}
}
```

Counts are illustrative. Define a versioned event schema and commit events before exposing the cursor. Do not populate progress from the frontend timer or guess node start/end from approximate elapsed time.

## 13. Run state, persistence, and restart behavior

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running
    running --> completed
    running --> completed_with_fallbacks
    running --> failed
    running --> interrupted
    running --> cancelled
    completed --> proposal_pending
    completed_with_fallbacks --> proposal_pending: only if plan remains valid
    proposal_pending --> approved
    proposal_pending --> rejected
    proposal_pending --> expired
    approved --> invalidated: input or policy revision changed
    approved --> emitting
    emitting --> outbox_written
    emitting --> emission_interrupted
```

No_go is a channel decision within a completed run, not the failed state. Unclear is a rights outcome, not automatically a job crash. A run can complete with fallbacks while individual channels are held/no_go. Only domain-valid eligible proposals can be approved.

### Persistence model

| Table / artifact | Contents |
| --- | --- |
| `datasets` | Registered public path reference, fingerprint, schema state, as_of_date |
| `usecases`, `usecase_revisions` | Spec/graph/layout versions, owner, template/policy digests |
| `jobs`, `runs`, `run_nodes` | Queue/lease, input snapshot, execution state, actual start/end and errors |
| `run_events` | Monotonic per-run sequence, typed payload, replay cursor |
| `artifacts` | Run/proposal owner, relative path, kind, checksum, completion marker |
| `proposals`, `approval_decisions` | Immutable candidate snapshot, approver, digest, status/reason/expiry |
| `emission_receipts` | Unique proposal digest, idempotency key, staged/final paths and checksums |
| `audit_events` | Who changed spec, submitted/rejected/approved, emitted, or attempted a forbidden action |

Keep big rights/schedule/result payloads in run-scoped files or indexed artifact tables with pagination; metadata SQLite rows need not contain every raw CSV row. Use transactions for queue claims, revision changes, and approval/emission transitions. Create a connection in the process/thread that owns it and configure concurrency intentionally.

For phase one, a crashed computation is marked interrupted and rerun explicitly against the same snapshot; do not advertise node-level resume. Browser reload reattaches to a persisted run and never restarts it. To claim the optional durable-workflow technique later, add genuine checkpoints and measure repeated steps/model spend after forced crashes. Saved final JSON alone does not prove durable workflow.

## 14. Graph-to-runner adapter

The freeform prototype graph is not executable configuration by itself. Add a server-owned Media template compiler:

1. Map UI node type → installed block name, semantic version, input/output/settings schemas, allowed stage, and manifest.
2. Validate node/edge IDs, references, compatible ports, required dependencies, acyclicity, reachability, and mandatory validation/approval gates.
3. Fix statement parameters in the judging profile. Research overrides are explicit alternate profiles with recorded labels.
4. Compile logical dependencies into the current runner's ordered steps and `$step.output` references. Reject an unsupported DAG/loop instead of silently dropping it.
5. Save graph layout separately from executable steps; a move on the canvas changes layout, not business logic.
6. Preserve canonical `results:` mappings for rights/channels/schedule/titles and record the compilation digest.

The registry adapter must explicitly map UI `kind='decision'` to manifest `use_case_types=['decision_intelligence']`, and UI camel-case fields to actual Python settings/ports without dropping unknown keys. Manifest setting descriptions/defaults alone do not define runtime types: use the installed Pydantic settings/input/output schemas. Render booleans, nullable values, bounded numbers, enums, lists and read-only structures appropriately; reject unsupported settings rather than coercing all values to strings. A generic connection is not a valid typed input binding until the compiler assigns/validates its port.

Phase one should ship a constrained Media template with editable allowed settings. Arbitrary block rearrangement comes after type/gate validation is implemented. The UI's Delete, Off, and cross-kind templates must not bypass the Media launch policy.

## 15. Frontend changes by owning file

| File / area | Required Media change |
| --- | --- |
| `src/data/taxonomy.ts` | Add Media area, FAST launch subject, relevant tables/KPIs/template; remove Retail assumptions only in the Media path. |
| `src/data/studio-mock.ts`, `src/lib/blockInfo.ts` | Bridge real manifest-backed blocks/settings/details; keep mocks explicitly separated from connected mode. |
| `src/pages/Onboarding/`, `src/components/studio/SpecFields.tsx` | Dataset/territory/owner/approver and fixed launch-week context; persist real spec IDs/revisions. |
| `src/lib/spec.ts`, new API adapter/hooks | Server-backed draft/run references and optimistic updates; browser cache cannot become authoritative. |
| `src/lib/intake.ts` | Media starter graph from the canonical template, not a generic approval/write-only graph. |
| `src/pages/Studio/` | Invoke validation/jobs; project real execution/approval state into panels; selected run and draft stay distinct. |
| `LibraryPanel`, `PropertiesPanel`, `Canvas` | Actual block contracts, port validation feedback, evidence/output artifacts, and protected nodes. |
| `useTestRuns`, `RunPanel`, `RunsView` | API run adapter replacing sample timers, real node/usage/error events, persistent history. |
| `ReportView`, `report.ts` | Media opportunities, rights/evidence drawer, seven-day schedule, exact economics, approval cards. |
| `ManageView`, `lifecycle.ts`, `TopBar` | One authoritative readiness source; proposal/decision/outbox states, accurate labels and no fake live-stream launch. |
| `AssistantPanel` | Keep setup/editor helper distinct from execution agent; display only verified backend outcomes in connected mode. |

Continue to compose affectUI primitives without editing generated `src/components/ui/`. Keep both themes and token-only colors. All screenshots and target-screen details are in the [UI flow guide](MEDIA_UI_FLOW.md).

For Media, replace the inherited target choices with **local outbox only**, and present actions as **Request programming-head approval** / **Write approved local package**, not a claim that Go live starts streaming. Remove/disable Media paths to ERP or real-write targets server-side as well as in the UI. Editing a draft while viewing a run must visibly distinguish draft revision from executed revision. Debounced saves, undo/redo, cross-tab edits, poll retries, offline/reconnect and stale validation must not overwrite a newer spec or show a current approval badge for old inputs. Preserve readable rights/evidence/schedule views and Fix navigation in both themes and narrow layouts.

## 16. Backend file layout and dependency boundaries

Proposed additions, keeping the reusable domain blocks separate from demo infrastructure:

```text
blocks/
  build_media_graph/{block.py,manifest.yaml,test_block.py}
  review_contract_clauses/{block.py,manifest.yaml,test_block.py}
  verify_rights_evidence/{block.py,manifest.yaml,test_block.py}
  validate_media_plan/{block.py,manifest.yaml,test_block.py}
  finalize_media_outputs/{block.py,manifest.yaml,test_block.py}
  ... existing nine Media blocks ...
demo/media_api/
  app.py, routes/, schemas/, auth.py
  repository.py, migrations/, jobs.py, worker.py
  compiler.py, runner_adapter.py, proposal_service.py, emission_service.py
  tests/
usecase/usecase.yaml                 # canonical Media CLI chain and results mapping
research/                           # evaluator, blind labels, comparisons/ablations
runs/media/{run_id}/                 # runtime artifacts, ignored from Git
outbox/media/{proposal_id}/          # approved local package, ignored from Git
docs/media/                         # this plan and actual UI evidence
```

The names/layout are a proposal, not files already implemented. Python 3.11+ is required by the project; the shell's default `python` observed during documentation was older, so use the project's `uv` environment rather than assuming bare Python is suitable. Pin/install any API dependency through the project environment when implementation begins. No model/provider choice or paid call is required to read this plan; use `FakeModel` for automated tests.

If real node-start/end event streaming is wanted, add an optional tested event callback to `usecase/run.py` while preserving its existing defaults and CLI outputs. Do not modify `contract/` simply to serve HTTP, and do not parse human console summaries as a stable event API. A first adapter may expose run-running plus completed-node events available from actual records, accurately labeled.

## 17. Research and required techniques

The required research question names whole-contract model vs relevant-clause search plus model vs extracted-field rules. Plan the three-way comparison to cover that question; the handbook's universal minimum is at least two methods. Existing tooling attempts all three. Report queue accuracy, citation-aware cleared accuracy, wrongly cleared pairs, effect on go/no_go and schedules, cost, runtime, abstentions, and failures. Use the same sampled cases/configuration and include blind human labels and fresh-seed results. Distinguish a sampled comparison from full-queue evaluation; do not silently present 150 sampled pairs as coverage of every queue pair. Repeat model comparisons 2 or 3 times, reporting spread and actual cost; seek authorized budget if execution is not possible rather than inventing results.

Mandatory capabilities still need direct evidence: validated/repaired structured output; labeled comparison; an actual tool-using agent with stop conditions; runtime knowledge graph queried by that agent; raw/clean/KPI layers; programming-head approval; and generated scorecard. A parser model call, an unused graph, or UI animation does not meet those requirements.

Proposed additional handbook-listed techniques, to be selected and measured rather than claimed in advance:

| Technique | Without / with experiment | Measurements |
| --- | --- | --- |
| Hybrid search with reranking | Lexical retrieval baseline vs lexical + local semantic retrieval/reranking, holding the model and cases fixed | Key-clause recall, citation-aware rights accuracy, wrongly cleared, tokens, total latency/cost; include amendment/music cases. |
| Tracing with cost and latency per step | Unoptimized repeated interpretation vs trace-informed digest cache/batching on identical inputs | Repeated calls, spend, latency, unchanged/failing decisions, cache validity under changed documents. Tracing's existence alone is not an ablation result. |

The research comparison itself does not count as an extra technique; simple search, basic approval, or mandatory graph use must not be double-counted. The existing source's classifier/date/amendment/schedule ablations are useful domain measurements, but not automatically two of the handbook's listed optional techniques. Record failed or neutral results honestly.

## 18. Implementation sequence and acceptance tests

| Phase | Work | Completion evidence |
| --- | --- | --- |
| A. Freeze and audit baseline | Inspect current branch, signed schema, generator/blocks/scorer; reproduce offline checks and missing-key behavior | Existing results reproduced or gaps recorded; no UI dependency for CLI. |
| B. Domain guarantees | Add runtime graph, bounded rights agent, evidence and independent plan validators; integrate canonical YAML | Fake-model tool/repair/cap/fallback tests; all pairs answered; no unsafe promotion to cleared. |
| C. API and durable runs | Add spec/dataset registry, template compiler, queue/worker, run artifacts and progress | HTTP start returns quickly; browser reload attaches; isolated runs do not overwrite artifacts; no key in System. |
| D. Media UI path | Add taxonomy/template, actual block palette, Validate/Test/API states | Decision → Media → run completes; screenshots show Media data rather than Marketing samples. |
| E. Reports and approvals | Rights/evidence/schedule/economics views; immutable approval and approved-emission adapter | Unauthorized/stale/rejected/expired proposals write nothing; approved exact payload writes local package once. |
| F. Eval and research | Fresh/cross-team data, blinded labels, pass test and optional-technique ablations | Results + full diagnostics + scorecard; with/without numbers; no-key run still works; actual approval demo. |

### Critical behavioral tests

- Territory split, future/partial windows, inclusive date endpoints, spread grants, amendment order/scope, conditional/conflicting/missing-date grants, partial-episode music, missing episodes.
- Every queue pair exactly once; invalid/duplicate IDs rejected; no key reads through Store, tools, graph construction, or API artifacts.
- Cleared citations resolve and support all required dimensions; invented refs/quotes cannot make a title schedulable.
- Schedule gaps, overlaps, wrong duration, an early repeat, out-of-order episodes, out-of-queue title, uncleared territory, and an incorrectly shortened nonfinal slot are rejected.
- Future-week leakage, zero trend mean, missing months, different title genres/ad rates, unique-title preparation cost, exact revenue=cost boundary, and local timestamp interval.
- Agent invalid structured output, failed repair, unknown tool, timeout, budget/step/case cap, failed retrieval and injected contract instructions all degrade safely and preserve run completion.
- Version conflict, cross-user access, changed proposal, forged approval, duplicate emission, worker crash mid-stage, and refresh/retry cannot bypass or duplicate approval-bound output.
- Same frozen snapshot through CLI/API yields the same business results (excluding IDs/timing); test/eval is unattended dry-run and emits no outbox files.

Run `make check` for implementation changes and meaningful API/UI flow tests. Source inspection and screenshots in this documentation task are not substitutes for those future checks.

## 19. Open decisions and practical risks

1. **Shared schema alignment:** the authorized implementation copied the supplied official file unchanged to `data/SCHEMA.md`; byte equality is verified locally. Publication is still pending. Its defaults are binding despite blank signature cells. Minute serialization of fractional ad slots remains a precision issue to resolve without inventing an unlisted alternative; local timestamps and GO-only exports are already fixed by the official file.
2. **Concurrent checkout:** source changed during review. Verify the active branch and current implementation before applying this plan; preserve other work.
3. **Model access and cost:** use the project's injected adapter and currently authorized provider. Historic research reports mention particular deployments; do not assume they remain available or priced correctly.
4. **Mandatory agent/graph evidence:** integrated graph and bounded review blocks now exist; local injected-model tests exercise graph tools and safe fallback. Real provider-backed comparison and technique ablations remain pending; offline pass scores do not prove those research requirements.
5. **Evidence/scorer limits:** validate formula provenance, composite keys, complete diagnostics, and adversarial schedules beyond whatever the current local scorer happens to accept.
6. **Identity:** the current email-only UI is a demo session. An actual programming-head authorization requires an API-owned verified session/role; selecting a role in the browser is insufficient. A single-machine demo identity fixture must be labeled as such.
7. **Scale:** thousands of titles and many schedule rows require pagination and precomputed summaries; avoid putting every record into canvas props. Keep model routing capped and observable to meet the handbook's runtime expectations.
8. **Scope:** prioritize the passing Media CLI system and a thin connected Studio path. Optional streaming operations and broad product features would delay the requested launch-decision flow.

## 20. Definition of done for this Media integration

- A user selects Decision Intelligence → Media and Entertainment → FAST channel launch.
- Setup persists a real versioned spec and registered dataset; the canvas shows actual executable Media blocks.
- Validate returns authoritative typed/domain checks; Test run executes the same blocks as the CLI and shows actual node results, model usage, and safe fallbacks.
- The report exposes all queue decisions with clause evidence, each channel's selected titles and valid seven-day schedule, and reproducible economics.
- A verified programming head approves the exact proposal; only that snapshot can create the local plan, schedule, and launch request. Reject/expiry/edits cannot write.
- Results/eval keep the official record contract and work without a key; pass-test and research evidence are measured on fresh and cross-team data.
- Required capabilities and at least two listed optional techniques have actual evidence, not only labels.

The current [implementation record](MEDIA_IMPLEMENTATION.md) distinguishes locally verified integration from the submission obligations above that remain unverified.

## 21. Handbook delivery and team checklist

These are delivery obligations, not additional Media product screens. Track them separately from operational readiness:

- The mid-point evidence consists of generator/self-checks, key, blind 100-pair labels and disagreement rate, first results/scorecard, mentor-supplied cross-team run, and a passing block contract test.
- Before hand-in, a fresh copy runs `make check`, `make data`, `make eval` and `make demo` with only documented configuration; keep secrets in ignored environment configuration.
- Hand in the repository at the `final` tag, the one-to-two-page decision note, `usecase/usecase.yaml`, scorecard with optional-technique ablations, and the five-minute recorded video. The handbook names 11 December; the exact cutoff is announced externally and is not inferred here. Do not create the tag, publish, push, or record video merely because this document lists it.
- Demo from the final tag: problem, end-to-end run, actual programming-head approval/local outbox using the documented non-dry-run approval path, research evidence, and a failure plus response. The handbook allocates ten minutes plus five for questions; nothing changes after the final tag for that submission.
- Each team member contributes a block/test/evaluation change and can explain it. This architecture document is not evidence that those human obligations are complete.
- The scoring gate requires passing checks, end-to-end eval/demo, all mandatory capabilities, at least two measured optional techniques, and synthetic data only. An attractive UI does not replace the gate.
- Handbook sample-review metrics are examples, not Media pass thresholds. Glossary raw/clean/KPI/dry-run/approval meanings apply; requirements specific to other verticals do not.

## 22. Audit status and edge-case acceptance catalogue

The [audit report](MEDIA_ARCHITECTURE_AUDIT.md) is the detailed source-to-plan matrix and edge-case acceptance catalogue. It separates corrections already made to this document from unimplemented backend work, reproduced local scorer limitations, and policy questions that require shared-schema/mentor agreement. Every required stage must still exist and run even where the pass test does not directly score it; merged/split stages require a decision-note rationale and unchanged outputs/pass test.

The [complete Media flow requirements](MEDIA_FLOW_REQUIREMENTS.md) specify 26 setup/business/approval/recovery/evaluation/development flows with inputs, UI/API behavior, normal outcomes, failure branches, and acceptance evidence. Use that catalogue together with the audit's 84 boundary scenarios as the implementation checklist.

The audit does not prove absence of every possible edge case. Its acceptance cases are required implementation work; passing source inspection or a permissive local scorer is not the same as passing the judges' fresh data.

## Current document readiness and implementation status

Updated 9 December 2026. The end-to-end design covers setup/authoring → validated public data → corrected KPIs → opportunity detection → contract interpretation/rights → title selection → schedule/validation → economics → GO-only output finalization → programming-head approval → local outbox, plus unattended evaluation, recovery and research. Canonical audit changes are incorporated in this plan. Precision questions and unverified semantic guarantees remain explicitly open; this is an implementation design, not an unconditional compliance certificate.

| Change / requirement | Implementation status | Evidence / limit |
| --- | --- | --- |
| Official schema, USD, defaults C1–C4 | Implemented locally | Official/reference/root copies match; launcher and reports use USD. |
| Canonical rights precedence | Implemented locally | Single full grant, U1–U4 priority, scoped music, amendments and evidence guard; current queued rights match 1,500/1,500. |
| Canonical evidence filename/ID pairs | Implemented locally | Current evidence-name audit passes; public snapshot resolution exercised in API/browser. |
| GO-only schedule results | Implemented locally | Independent validator and finalizer; all candidate decisions retained and only GO slots exported. |
| Generator margins and human labels | Existing data checked; human/research gates open | Current numeric/format checks pass. No regeneration authorized; human labels remain absent. |
| Connected Media taxonomy, subjects and KPIs | Implemented locally | Real Media entry, persisted API/worker/SQLite flow and actual report; other areas retain prototype behavior. |
| Agent/graph/approval/output guards | Implemented; bounded local evidence | Graph tool/cap/fallback tests and real local approval/outbox flow pass. Provider-backed research is pending; identity is a local demo fixture. |
| Tests / publication | Local verification only | New test files/results/screenshots are ignored by user instruction. Required block-test distribution and fresh-clone readiness remain unresolved. Implementation is not committed/pushed. |

### Data fit for Studio fields and KPIs

The dataset fits the Media FAST launch use case. The taxonomy labels below are now connected UI labels and do not add CSV columns. Stable Media IDs are in the UI catalogue/API; official input data is preserved unchanged.

| Studio field / view | Media mapping | Source / derivation |
| --- | --- | --- |
| Decision type | Decision Intelligence | Existing Studio category; Media execution adapter |
| Business area | Media and Entertainment | New taxonomy option; do not retain Marketing sample dependencies |
| Subject areas | Archive catalogue; rights and contracts; audience demand; ad economics; channel launch | `titles`, `contracts`, `title_contracts`, `rights_queue`, `viewing_monthly`, `topics`, `trends_weekly`, `events`, `ad_demand_weekly`, `costs` |
| Rights KPIs | Cleared / not_cleared / unclear counts and rates; unresolved review load | Every queue-pair result, with territory filter and queue-size denominator |
| Demand KPIs | Latest interest, 12-week mean, uplift, event support | Canonical trend/calendar window and matching event source rows |
| Capacity KPIs | Eligible title count, distinct reference slot hours, validated 7-day coverage, violation count | Verified rights + inferred genre/year + durations/ad formula + schedule validator; reference pool and selected pool labeled separately |
| Economics KPIs | Revenue, prep/stream cost, margin, GO/no_go | Exact per-title formula, default C2 viewing population, territory/genre ad rates, unrounded decisions and USD display |
| Operational KPIs | Model cases/calls, caps/fallbacks, run state, approval freshness and output receipt | Real worker/agent/run/proposal records; these are not supplied by the input CSVs and must never be fabricated from sample data |

All rates must show their denominator and run/dataset revision. A theme's inferred genre is distinct from noisy catalogue genre. The live API returns persisted Media KPIs from that exact run; inherited retail Marketing samples are not used in this path. Evaluation accuracy and safety metrics belong to evaluator/research views and cannot be calculated in an operational key-free run by reading `_key`.
