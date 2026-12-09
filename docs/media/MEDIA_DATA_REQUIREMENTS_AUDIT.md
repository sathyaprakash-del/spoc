# Media generated-data requirements and quality audit

**Current local checkpoint, 9 December 2026:** See the [final implementation report](MEDIA_FINAL_IMPLEMENTATION_REPORT.md) and [machine verification](audit/MEDIA_FINAL_VERIFICATION.json) for shared-template alignment, the connection-form fix, live Kimi 3.1 run and current verification. Earlier counts/planning text below are historical where superseded. The separate connection gate and access-code mechanism have now been removed; Media reuses the Studio email with server-configured local roles.

**Current implementation addendum (9 December 2026):** this document retains its original review evidence and target acceptance requirements. See [current implementation](MEDIA_IMPLEMENTATION.md) and the [live log](MEDIA_IMPLEMENTATION_LOG.md) for changes and executed checks after that review. The original 47/3 canonical audit is historical; the [current recheck](audit/MEDIA_IMPLEMENTATION_CANONICAL_RESULTS.json) is 49 pass / one missing human-label deliverable. Local implementation does not establish hidden-seed, cross-team or human semantic quality.

**Historical baseline notice:** this report was written against the older repository schema before the user supplied the ready-made [canonical Media schema](../references/Statement_7_Media_SCHEMA.md). Its genre, contract-layout, language and metadata warnings must not be treated as current canonical failures. Use the [canonical schema verification](MEDIA_CANONICAL_SCHEMA_AUDIT.md) for the latest result. No data regeneration was requested or performed.

Reviewed 8 December 2026 on `media-plan-audit`. Dataset: existing `data/out`, statement 7, seed 42, as_of_date 8 December 2026. Its launch week is 15–21 December inclusive, with the schedule ending at local midnight on 22 December.

**Result:** the current dataset satisfies the automated binding-layout, full-row/reference, key-coverage, required plant/tag-count and key-conditioned numerical checks performed here. The existing offline Media System also passes its local scorecard on this dataset. **It does not fully match the repository's documented template/schema profile, and human quality validation remains incomplete.** Do not label the dataset fully signed off or judge-ready solely from this run.

The primary audit recorded **71 passes and 8 warnings**; supplemental checks recorded **6 passes and 2 warnings**. That is **87 checks, 77 passes, 10 warnings, no recorded hard failure**. Several warnings describe the same underlying schema/provenance issue; one is explicitly a limitation of an audit heuristic, not a dataset defect. The counts are diagnostics, not an overall certification score.

## Sources, scope, and evidence

- Binding requirements: [Statement 7](../references/Statement_7_Media.pdf), pp2–4, and [Handbook](../references/Gradient_Handbook.pdf), sections 5–8.
- Repository expectations: [SCHEMA.md](../../data/SCHEMA.md), [data README](../../data/README.md), [template README](../../data/templates/README.md), [contract pool](../../data/templates/contracts.json), [synopsis pool](../../data/templates/synopsis.json), and current generator source.
- [Primary machine-readable validation](audit/MEDIA_DATA_VALIDATION_RESULTS.json), including SHA-256 for all 616 input files, all row counts, check details and per-theme calculations.
- [Supplemental checks](audit/MEDIA_DATA_SUPPLEMENTAL_CHECKS.json): amendments, placeholders, episode IDs, tagged-case relationships and metadata drift.
- [Auditor source](audit/MEDIA_DATA_VALIDATOR.py.txt), executable with the root environment from the repository root. The text extension keeps audit evidence outside application source checks.
- [Existing-System offline scorecard](audit/MEDIA_OFFLINE_BASELINE_SCORECARD.md). Full run/results artifacts are in ignored `runs/media-data-audit/`.

Dataset files were not modified. SHA-256 inventories matched before and after the full audit. `_key` was read only by the evaluator-side audit and scorer. The offline System received `model=None` and its normal Store; it did not use the structured truth as input. No provider/model call or real outgoing action was performed.

## Check 1 — Dataset files and binding schema

All 11 required CSV files, metadata, answer key, and 600 contract documents are present. CSV was decoded as UTF-8 and all rows were scanned, totaling **999,855 CSV data rows**.

| File | Actual rows | Checked expectation / result |
| --- | ---: | --- |
| `titles.csv` | 5,000 | Minimum 5,000 met; all 10 binding columns present. |
| `contracts.csv` | 600 | Required contract index and approximately 600/minimum-size profile met. |
| `title_contracts.csv` | 5,225 | Referenced title/contract IDs exist; no duplicate logical links. |
| `territories.csv` | 15 | Two-uppercase-letter codes, nonempty regions. |
| `rights_queue.csv` | 1,500 | Unique title/territory pairs; referenced titles and territories exist. |
| `viewing_monthly.csv` | 900,000 | Twelve monthly rows per title/territory in this data; all rows scanned. |
| `topics.csv` | 100 | Required topic fields; 100 distinct topics. |
| `trends_weekly.csv` | 78,000 | 100 ×15 topic/territory groups ×52 weeks. |
| `events.csv` | 50 | Required event fields, allowed kinds, valid dates, valid related topics. |
| `ad_demand_weekly.csv` | 9,360 | 12 actual genres ×15 territories ×52 weeks; differs from the schema's illustrative ten-genre profile. |
| `costs.csv` | 5 | All five binding cost keys, finite nonnegative values. |

All binding columns are present. No malformed row shape or duplicate declared logical key was found in the checks. IDs were treated as strings. Full-row checks found no invalid small-table foreign references, invalid viewing title/territory references, or mismatched viewing catalogue genres.

The ISO-code check here validates code syntax and membership consistency; it is not a fresh external ISO registry audit. The Statement permits any valid declared countries/regions rather than one hard-coded country list.

## Check 2 — Dates, value ranges, and history completeness

- Metadata identifies statement 7 and a valid as_of_date. Launch dates are derived from it, not the host's clock.
- Actual viewing months are December 2025 through November 2026, matching the current schema's twelve months before the as_of month. Every observed title/territory group has at most twelve distinct months; no duplicate monthly key was found.
- All 1,500 topic/territory trend groups and 180 genre/territory ad groups have 52 distinct weekly observations. The latest eligible week starts 7 December 2026, and all required twelve calendar weeks through it are present in every trend group.
- Weekly rows use Mondays. Search interest is an integer in 0–100; fill rate is finite in 0–1; CPM and viewing hours are finite and nonnegative.
- Title durations are positive integers; film/episode and cold/warm values are valid; episode identifiers and series/episode keys are consistent in the performed checks.
- Required event kinds and dates are valid. All five cost values are finite/nonnegative. Future-week exclusion remains a System requirement even when the data contains eligible complete windows.

## Check 3 — Contracts, structured terms, and answer key

There are **600 indexed and readable contract documents** and **1,794 numbered clause instances**. The audit found:

| Check | Observed result |
| --- | --- |
| Contract path exists and stays inside contract folder | Pass for all indexed documents. |
| Schedule A title IDs match `title_contracts.csv` | Pass for all 600 documents. |
| Key clause references resolve to actual numbered clauses | Pass; no missing referenced clause ID. |
| Stored structured terms match rendered clauses/title membership | Pass for all 600 structured contracts. |
| Amendment index points to existing contracts and has no cycles | Pass. |
| Unfilled template placeholders | None detected in contract text. |
| Full structured title truth | 5,000 titles, consistent with all 1,480 distinct queued-title key records. |
| Rights key matches queue exactly | 1,500 key records for the same 1,500 pairs; no missing/extra pair. |

The evaluator-only folder also contains `structured_terms.json`, a 100-pair blind sheet and a comparison template. The full structured title truth allowed the evaluator to recompute economics without pretending an incomplete synopsis heuristic was authoritative. These files must stay excluded from the System and its agent/API tools.

Document-versus-structured-term equality proves that the stored terms were rendered consistently. It does **not** independently prove that each legal-style clause has the intended interpretation; that is part of the still-pending human review and adversarial/fresh-data testing.

### Rights label distribution

| Label | Pairs | Share |
| --- | ---: | ---: |
| cleared | 552 | 36.8% |
| not_cleared | 528 | 35.2% |
| unclear | 420 | 28.0% |

Both required negative/unclear proportions are at least 25%.

### Required tagged cases

| Tag | Tagged pairs | Additional relationship check |
| --- | ---: | --- |
| territory_split | 40 | 20 distinct titles have a cleared label in one territory and another label elsewhere. |
| window_later | 100 | Referenced period dates explicitly begin after the launch week; key says not_cleared. |
| amendment | 60 | Tagged titles have linked amendment contracts. This is linkage evidence, not an independent proof of every override interpretation. |
| missing_episode | 10 | Ten tagged distinct titles are adjacent to real catalogue gaps in five series. |
| music_partial | 60 | Required count present; existing-System rights decisions match key. Episode-level music semantics still need independent human/adversarial review. |

The required ≥2 tagged pairs per case are present. The distinction between missing episode and a present-but-uncleared episode remains in the architecture's acceptance tests.

## Check 4 — Planted opportunities and fixed economics

The key has exactly **six go themes and three no_go traps**, with one trap each for `no_fast_rights`, `music`, and `window_ended`. All nine themes are trending in their territories. Exactly nine theme/territory proposals were found by the offline System; no extra trending proposal appeared in that run.

The evaluator recomputed the Statement formula from public numeric rows, evaluator-only full title truth, and key rights labels. It used all fitting cleared titles, each once for preparation cost, each title's genre rates, twelve-month means, `/4.3`, latest eligible ad rates, and seven stream-cost days. This is **key-conditioned numerical consistency**, distinct from judging the System's predicted genres/rights independently.

| Theme | Territory | Uplift | Cleared slot hours | Revenue / cost | Planted constraint |
| --- | --- | ---: | ---: | ---: | --- |
| Action | FR | 3.057 | 116.13 | 40.85× | Meets uplift ≥1.5, slots ≥24h and revenue ≥1.3×cost. |
| Animation | DE | 3.057 | 110.92 | 40.71× | Meets all three. |
| Comedy | ES | 2.984 | 114.15 | 46.16× | Meets all three. |
| Crime | IT | 3.225 | 117.18 | 40.50× | Meets all three. |
| Documentary | NL | 3.051 | 115.40 | 38.25× | Meets all three. |
| Drama | SE | 2.974 | 116.85 | 40.40× | Meets all three. |
| Family trap | GB | 3.574 | 10.28 | 14.15× | Trending but fewer than 24h cleared slots. |
| Horror/music trap | IE | 2.710 | 7.20 | 27.71× | Trending but fewer than 24h cleared slots. |
| Music/window trap | US | 3.514 | 9.15 | 18.61× | Trending but fewer than 24h cleared slots. |

The traps look profitable and must still be no_go because rights/capacity prevent a valid schedule. The runtime go threshold remains revenue strictly greater than cost; the 30% cushion is a planted-opportunity requirement.

Amounts follow the current schema's INR convention; the current metadata does not explicitly repeat currency, which is recorded below as a traceability warning. Exact numerical results and underlying assumptions are in the primary JSON.

## Check 5 — Actual offline System compatibility

Executed the existing canonical Media use case in the newly created root environment, with `model=None`, unattended dry run, and a separate ignored results/run directory. No provider access was used.

| Measure | Observed |
| --- | --- |
| Pipeline | All 10 steps completed; the programming-head approval remained pending as required in dry run. |
| Rights | 1,500/1,500 exact labels with required key clause refs; zero wrongly cleared. |
| Genuine opportunities | 6/6 go. |
| Traps | 0/3 go. |
| Schedule | Six channels, 528 slot rows; local scorer reported no rule violations. |
| Output record counts | rights 1,500; channels 9; schedule 528; inferred titles 1,480. |
| Model calls / charged model cost | 0 / 0. |
| Run time | About 65 seconds in this local run. |
| Outbox | 13 planned files; no actual outbox writes. |
| Existing local scorecard | PASS. |

The [offline scorecard](audit/MEDIA_OFFLINE_BASELINE_SCORECARD.md) contains the full result. This is one dataset and one offline configuration. It does not prove fresh-seed/cross-team generalization, mandatory agent/graph use, correctness of the answer key, or approval authorization. The [architecture audit](MEDIA_ARCHITECTURE_AUDIT.md) separately reproduces weaknesses in the local scorer, so local PASS is not a substitute for independent validation.

## Check 6 — Template/schema mismatches and quality findings

| Finding | Evidence | Interpretation and required follow-up |
| --- | --- | --- |
| Contract layout differs in all 600 documents | Actual documents use `## Terms` and comma-separated Schedule A; schema describes `## Clauses` and bullet lists. | Binding Statement requires numbered clauses/final Schedule A but not these exact Markdown choices. Current parser handled this data, so record shared-schema/template drift rather than invent a binding failure. Agree the canonical layout or document supported variants. |
| Genre pool differs from committed synopsis pool | Actual data has 12 genres; animation, crime, music, war, western are absent from the committed ten-genre pool. | Schema explicitly says the unconfirmed genre list must not be hard-coded. This is provenance/agreement drift, not proof the new genres violate the Statement. Reconcile source pool, template version and shared schema. |
| Current generator's territory pool differs | Ten dataset country codes are absent from the current generator's declared country pool. | Valid cross-team data may differ. Establish whether this dataset is an alternate/mentor source or should be reproducible by this exact generator. Do not assume the current source regenerates these files from seed alone. |
| A documented agreed-extra column is missing | `titles.language` is described in schema but absent from output. | Not a binding Statement column. Confirm the actual shared schema/sign-off; add/remove only through agreement, not a silent audit edit. |
| Documented metadata params are missing | launch_offset_days, launch_days, currency, schema_version absent from params. | Current System gets dates right from as_of_date/defaults, but metadata does not fully match the schema documentation. Make the intended reproducibility/version contract explicit. |
| Alternate pool provenance is incomplete | Metadata has a source-pool hash; no `data/templates/manifest.json` exists. | Manifest is optional, so its absence alone is not noncompliance. The hash plus differing pools is insufficient evidence of exact committed template origin/reproducibility. Record the actual source manifest/version and allowed paraphrase fraction. |
| Human review incomplete | Metadata says pending; all 100 human_label cells in the blind sheet are empty. | This is a real remaining handbook deliverable. Provide the labeler only the blank sheet/contracts, keep generator-label comparison hidden, then adjudicate and report disagreement. |
| Simple audit synopsis heuristic is incomplete | 982 titles unmatched and 335 queued-label disagreements under a deliberately small prefix heuristic. | This is a limitation of that audit heuristic, **not** evidence of 335 bad dataset labels. Final economics used the full structured truth instead. Human review of synopsis/genre remains needed. |

### Quality and difficulty observations

- 4,468 distinct synopsis texts among 5,000 titles; 532 extra rows repeat an existing synopsis text. Duplicate synopsis text is not forbidden, but evaluate whether repetition weakens semantic testing.
- 66 distinct clause-body texts across 1,794 clause instances, with varied contract IDs/title lists/territories. Reusable clause templates are expected; low wording diversity can still make research artificially easy.
- The full structured truth marks 500/5,000 catalogue genres as wrong (10%); 173 of the 1,480 queued titles differ from catalogue genre. This is intentional noise the System must handle, not automatically bad data.
- Genuine opportunities have roughly 38–46× revenue/cost in the evaluator calculation, far above the required 1.3× planted cushion. The Statement allows that, but such large margins do not exercise near-break-even reasoning.
- Current deterministic rules score 100% on this data. As the data README warns, that alone provides little evidence of model value or robustness. Add truthful unfamiliar wording, meaningful conflicts/amendments, date/precision boundaries and decision-near cases in agreed future datasets while preserving the exact planted requirements.
- This audit did not measure real-world realism or establish that text depicts genuine licenses. Metadata explicitly marks actual_streaming_rights=false; use the dataset only as a synthetic benchmark.

## Check 7 — Remaining work and limits

1. Complete the 100-pair blind human labeling and record adjudicated disagreement; current templates are blank.
2. Reconcile shared schema/template/country/genre/metadata version and actual dataset provenance. The audit did not modify the agreed schema or generated data.
3. Reproduce the actual dataset from its committed generator/pool, compare same-seed manifests, and run different/fresh seeds. These generation experiments were not performed in this read-only audit.
4. Review contract/rights/music/amendment interpretations independently; matching stored structured terms and the System to the same key is not independent truth validation.
5. Run future agreed stress/fresh/mentor-provided cross-team datasets, model/agent budget cases and optional-technique ablations. No paid-provider test was performed here.
6. Keep structured_terms, answer key and comparison labels out of the operational System, Assistant, API artifacts and graph tools. An evaluator may use them; a launch decision cannot.

The completed outcome is a measured structure/consistency/compatibility audit with explicit quality and agreement gaps. It is not a claim that every possible data error has been excluded or that all human deliverables are complete.
