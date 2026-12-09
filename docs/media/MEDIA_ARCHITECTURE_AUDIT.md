# Media architecture audit — PDF requirements, UI flows, and edge cases

**Current local checkpoint, 9 December 2026:** See the [final implementation report](MEDIA_FINAL_IMPLEMENTATION_REPORT.md) and [machine verification](audit/MEDIA_FINAL_VERIFICATION.json) for shared-template alignment, the connection-form fix, live Kimi 3.1 run and current verification. Earlier counts/planning text below are historical where superseded. The separate connection gate and access-code mechanism have now been removed; Media reuses the Studio email with server-configured local roles.

**Current implementation addendum (9 December 2026):** this document retains its original review evidence and target acceptance requirements. See [current implementation](MEDIA_IMPLEMENTATION.md) and the [live log](MEDIA_IMPLEMENTATION_LOG.md) for changes and executed checks after that review. The original 47/3 canonical audit is historical; the [current recheck](audit/MEDIA_IMPLEMENTATION_CANONICAL_RESULTS.json) is 49 pass / one missing human-label deliverable. Local implementation does not establish hidden-seed, cross-team or human semantic quality.

**Canonical update:** the user subsequently supplied the organiser's ready-made [version-1 Media schema](../references/Statement_7_Media_SCHEMA.md). It settles several items previously described here as awaiting agreement. This report preserves the earlier PDF/source audit; use the [canonical verification](MEDIA_CANONICAL_SCHEMA_AUDIT.md) and updated architecture for the current defaults. Old unsigned-schema/genre/layout warnings are historical, not findings against the new file.

Current change disposition: the implementation plan now specifies USD, default C1–C4, closed rights precedence, canonical evidence source/IDs, stronger generator guarantees, the required human-label file and post-forecast GO-only schedule finalization. See its [readiness and implementation status](MEDIA_BACKEND_ARCHITECTURE.md#current-document-readiness-and-implementation-status) for the source-backed pending-code checklist. These are documentation corrections; current application code has not been modified by this review. Historical P04 is withdrawn because its ten-minute fixture lies outside the canonical duration domain.

Reviewed 8 December 2026 on branch `media-plan-audit`. Scope: **Media Decision Intelligence only**. Backend/application code was not changed. The sources were the complete five-page [Statement 7](../references/Statement_7_Media.pdf), complete ten-page [Gradient Handbook](../references/Gradient_Handbook.pdf), the [architecture plan](MEDIA_BACKEND_ARCHITECTURE.md), [UI guide/screenshots](MEDIA_UI_FLOW.md), and selected owning source files at commit `fd1c9bd27bb88b0840a0a8fd432f408483089c99`.

**Conclusion:** the six-stage architecture is aligned in direction, but the original document needed specific corrections before implementation. Twelve groups of corrections are recorded below. This report contains the source coverage matrix, four focused probes, and 84 edge-case acceptance cases. The companion [flow requirements](MEDIA_FLOW_REQUIREMENTS.md) defines every in-scope operational/development flow and its failure branches.

**Status language:** “Covered” means required behavior is described in the updated plan. “Corrected” means this audit changed the documentation. “Agreement” means the PDFs leave a policy open or the current schema is not demonstrably signed off. None means the backend implementation or future acceptance tests have passed.

## Check 1 — Statement 7 and Handbook coverage

### Statement requirements

| ID | Source | Requirement | Updated plan location / result |
| --- | --- | --- | --- |
| S01 | S7 p1 | Media launch decision; programming head, rights/legal, ad sales users | §§1,3,11,15; covered. Other verticals and later adaptive streaming remain out of scope. |
| S02 | S7 p1 | Six stages in order; block split is a team design choice | §§3,6,18; covered. Supporting genre/graph/validation work is added without removing a required stage. |
| S03 | S7 p1 | Archive/viewing/ad input; clean and KPI measures by required dimensions | §§5,6,9; corrected to require validated clean inputs and genre-corrected KPI refresh. |
| S04 | S7 p1 | Propose themes using trends/events/ad demand | §§3,6,9; covered, with future rows excluded and all required territories processed. |
| S05 | S7 pp1–2 | Every rights-queue pair gets one of three labels with clauses | §§6–8,10; corrected final-result lineage and queue-level completion. |
| S06 | S7 p2 | Tool-using agent searches contracts/catalogue/business graph/demand | §8; covered. Actual agent/graph runtime remains implementation work. |
| S07 | S7 p2 | Whole launch week is as_of_date +7 through +13 inclusive | §§5,7,9; covered; no server-clock substitution. |
| S08 | S7 p2 | FAST grants only; ambiguous/conflicting/missing-date terms unclear | §§7–8; covered; agent routing broadened beyond syntax failures. |
| S09 | S7 p2 | Regions expand through territories; code exclusions win; dates inclusive | §7; covered, with boundary acceptance cases. |
| S10 | S7 p2 | Amendments in number order, only named clauses replaced | §7; covered; title scope and file-local citations retained. |
| S11 | S7 p2 | Programming-head approval; cleared citations cover territory/right/dates | §§7,11; covered; no approval overrides an unsupported clearance. |
| S12 | S7 p2 | Twelve-month genre mean, missing months zero, /4.3 weekly conversion | §9; covered; denominator population and extra-history boundaries made explicit. |
| S13 | S7 p2 | Latest eligible weekly interest / twelve-week mean, latest included | §9; corrected consecutive-calendar-window wording; missing trend data is not automatically zero. |
| S14 | S7 p2 | Per-title genre fill/CPM and exact revenue formula | §9; covered; corrected genre must reach all consumers. |
| S15 | S7 p2 | Unique-title prep cost + seven channel-days; go strictly revenue > cost | §9; covered; parentheses separate channel cost from title sum; equality is no_go. |
| S16 | S7 p2 | Continuous local seven-day schedule, no gaps/overlaps, final-only truncation | §9; covered; zero/negative/out-of-range slots explicitly rejected. |
| S17 | S7 p2 | Series in order, restart episode 1, missing episode skipped/logged | §9; corrected first-available wording; unavailable episode-1 policy needs agreement. |
| S18 | S7 p2 | No title restart within 24h; exact ad-adjusted slot formula | §9; covered; fractional-slot minute serialization needs agreement. |
| S19 | S7 pp2–3 | Binding files/columns and minimum sizes; agreed extras only | §5 and column inventory below; covered. No hidden dependency on own generator's columns/graph. |
| S20 | S7 p3 | ISO codes, right enums, own episode year, tier/kind/fill/event domains | §§5,9; expanded explicitly. |
| S21 | S7 pp2–3 | Numbered clauses, amendment file ID, final Schedule A | §§5,7; covered. Missing section or conflicting title membership is a validation issue. |
| S22 | S7 p3 | Structured truth → rendered terms, committed templates, ≤30% paraphrased variants | §10; covered; no model during make data. |
| S23 | S7 p3 | Exactly six uplift≥1.5, ≥24h, revenue≥1.3×cost opportunities; three rights traps | §10; expanded; distinguish planted cushion from runtime profitability threshold. |
| S24 | S7 p3 | Queue labels ≥25% unclear and ≥25% not_cleared; affected-pair tags | §10; covered; exact subset counts are generator checks, not runtime truth inputs. |
| S25 | S7 p3 | Answer-key rights/themes/titles record shapes | §10 plus schema; covered. Key remains evaluator-only. |
| S26 | S7 p4 | rights/channels/schedule result shapes; pair IDs; set-valued lists | §§3,6,10; covered; no raw/verified rights split in exported results. |
| S27 | S7 p4 | Research named methods and separate wrongly-cleared reporting | §17; clarified three named methods vs handbook universal minimum of two. |
| S28 | S7 p4 | Exactly 100 blind human-labeled pairs; reconcile generator errors | §10; covered; a label sheet is not proof of completed human work. |
| S29 | S7 p4 | ≥95% citation-aware rights match; zero guarded false clearances | §3; covered; no claim that fallback safety guarantees accuracy. |
| S30 | S7 p4 | ≥5/6 genuine go; zero trap go; ≥60% matching and stated tie-break | §§3,10; covered; contested cross-theme assignment policy is an agreement item. |
| S31 | S7 p4 | Every schedule valid; five named tagged cases, at least two of each | §§9–10,18; covered and expanded in the edge catalogue. |
| S32 | S7 pp4–5 | Optional extensions only after own pass; handbook governs shared rules | §§3,21–22; covered; no optional streaming implementation implied. |

### Handbook requirements relevant to this submission

| ID | Source | Requirement / context | Updated plan location / result |
| --- | --- | --- | --- |
| H01 | HB p1 §1 | Statement 7 is Decision Intelligence, approval before external writes | §§1,3,11; covered. Internal in-memory clean/KPI writes still occur in dry run. |
| H02 | HB p2 §§2–3 | Daily milestones; Python 3.11+/uv; sample and team-repo workflow | §§16,21; covered as setup/delivery context; no branch/push/tag action inferred. |
| H03 | HB pp2–3 §§3–4 | Preserve contract; typed reusable blocks; truthful manifest and settings | §§6,14,16,18; covered. Frameworks/clients remain outside blocks. |
| H04 | HB p3 §4 | No block-to-block imports or direct connections/env reads; behavior tests | §§6,8,16,18; covered. Shared block model shapes must not become forbidden imports. |
| H05 | HB pp3,10 | Graph built from required files; raw → checked clean → KPI | §§4–6,8; corrected KPI lineage, graph tool use explicit. |
| H06 | HB p4 §5.1 | Shared CSV/date/week/month/list/bool/null format and metadata | §5; expanded; full binding headers below. |
| H07 | HB p4 §§5.1–5.3 | Key excluded from System; evidence on every result, resolvable IDs | §§4,7,10; covered; normalizers/validators required for non-rights records too. |
| H08 | HB p4 §5.2 | Seed reproduces all files; different seed varies docs; no hand-edited generated data | §10; covered; generator/scorer separated from System. |
| H09 | HB p4 §5.2 | Exact plants; tagged extras unless overlapping; unplanted rows require no action | §10; expanded explicitly. |
| H10 | HB p4 §5.2 | Both teams agree schema, unclear patterns and unspecified rules; mentor sign-off | §§5,19; covered. Original schema left unchanged by this audit. |
| H11 | HB p4 §5.2 | Synthetic data only; no real/private/copyright-copied content | §21 and flow requirements; delivery gate, not permission to import real archives. |
| H12 | HB pp4–5 §§5.3–5.4 | Partial results flag/errors; key and human labels both reported | §10; clarified stopped/partial status cannot masquerade as complete. |
| H13 | HB p5 §6 | Judges' scorer wins; fresh unseen seeds from both generators | §§3,10,18; covered; current local pass is not certification. |
| H14 | HB p5 §6 | Generator under 10min; eval under 30min; repeat model comparison 2–3 times | §§10,17; added explicit targets and spread reporting. |
| H15 | HB pp5,10 | Cross-team dataset only mentor midpoint exception; key error escalation within 24h | §§10,21; clarified access boundary and escalation. |
| H16 | HB p5 §6 | Eval unattended, no outbox, missing-key results still written | §§10–11; covered; interactive approval separate. |
| H17 | HB p5 §6 | Rules first, bounded unclear cases, model failure fallback, capped counts | §8; clarified pair completion and safe-but-not-necessarily-accurate fallback. |
| H18 | HB p6 §7 | Structured repair, comparison, tool agent, queried graph/layers, approval, scorecard mandatory | §§8,17–18; covered; existence is not demonstrated implementation. |
| H19 | HB p6 §7 | At least two listed optional techniques measured with/without, max four scoring | §17; covered; no double-counting research/baseline domain rules. |
| H20 | HB pp6–7 §8 | Local-only actions; injected model interface, priced cost ledger, secrets excluded | §§4,8,10–11,16,21; clarified unpriced is not zero cost. |
| H21 | HB p7 §§8–10 | Every member contributes/explains; midpoint evidence; final deliverables/video/demo | §21; added release/team checklist; human completion unverified. |
| H22 | HB pp7–8 §§10–11 | Fresh-copy commands, final tag, demo unchanged; gate then rubric | §21; covered. Gate: checks + eval/demo + mandatory capabilities + two optional proofs + synthetic data. |
| H23 | HB p8 §11 | Rubric: reusable 30, research 25, engineering 20, result 15, demo/team 10 | Delivery/research context; not a backend formula. Optional techniques up to 16 engineering points plus up to four for self-check/stop behavior. |
| H24 | HB p9 §§12–13 | Sample is illustrative, unscored stage still runs, splits/merges explained | §§21–22; covered; sample-review numbers are not Media targets. |
| H25 | HB pp9–10 §13 | Agent still mandatory even if imperfect; alternate provider through interface | §§8,16–17; covered; FakeModel needed in tests, universal offline production fallback not imposed. |
| H26 | HB p10 §14 | Glossary meanings; other vertical examples | §§4,6,10–11,21; relevant definitions used. Retail/banking/CPG/etc. definitions are context, not additional Media features. |

All fifteen source pages are accounted for. Relevance-based coverage does not copy unrelated vertical features into the Media product.

### Complete binding column inventory

This is a cross-check reference, not a new or replacement schema. Preserve [data/SCHEMA.md](../../data/SCHEMA.md) and the statement's precedence.

| File | Binding columns |
| --- | --- |
| `titles.csv` | `title_id, series_id, episode_no, kind, year, genre, cast, duration_min, synopsis, storage_tier` |
| `contracts.csv` | `contract_id, rights_holder, file, amends` |
| `title_contracts.csv` | `title_id, contract_id` |
| `territories.csv` | `territory_code, region` |
| `rights_queue.csv` | `title_id, territory` |
| `viewing_monthly.csv` | `title_id, genre, territory, month, viewing_hours` |
| `topics.csv` | `topic, genre, year_from, year_to, cast_member` |
| `trends_weekly.csv` | `topic, territory, week, search_interest` |
| `events.csv` | `event_id, date, territory, kind, description, related_topic` |
| `ad_demand_weekly.csv` | `genre, territory, week, fill_rate, cpm` |
| `costs.csv` | `key, value` |

Also required: contract Markdown documents with numbered clauses and final Schedule A, plus `meta.json` with `statement, seed, as_of_date, params`. The generator additionally writes `_key/answer_key.json`; it is never a System input. Required cost keys are impressions_per_viewing_hour, ad_minutes_per_hour, prep_cost_per_hour_cold, prep_cost_per_hour_warm, stream_cost_per_channel_day.

## Corrections applied to the architecture plan

These findings concern the design/document, not a claim that the current backend was fixed.

| Finding | Priority | Original risk | Correction / remaining work |
| --- | --- | --- | --- |
| F01 | High | “Restart at first available episode” weakened the episode-1 rule. | §9 now says episode 1; absent/ineligible episodes need explicit shared policy, not silent looping over a subset. |
| F02 | High | A verifier could downgrade rights while judging output still emitted pre-verification labels; raw schedules could bypass validation. | §6 now binds selection and `results.rights` to verified results and exported schedules to validated rows. |
| F03 | High | Existing KPI stage aggregates raw catalogue genre before genre correction; raw/clean/KPI lineage was underspecified. | §6 adds corrected-KPI refresh/clean projection prerequisite and updates the dependency diagram. |
| F04 | High | Agent routing only on unknown syntax could miss recognized but unresolved conflicts; per-case completion confused with queue completion. | §8 routes unresolved semantic cases and requires every pair answered after caps/fallbacks. |
| F05 | High | Total-slot rounding was not specified; cost indentation could put channel streaming cost inside the title sum. | §9 preserves exact formula, isolates once-per-channel stream cost, and flags fractional-minute serialization for agreement. |
| F06 | High | Reusing a top-80 selection cap could discard a valid ≥24h title pool. | §6 requires feasibility-aware selection before truncation; source counterexample below. |
| F07 | High | Permissive local scorer and stopped/partial status could produce a success-looking validation. | §§9–10 require independent positive-slot/series/identity checks, honest complete/errors, and full wrong-case diagnostics. |
| F08 | Medium | Complete input domains, planted/unplanted promises and actual 12-calendar-week boundaries were not explicit enough. | §§5,9–10 expand enums/formats/metadata, exact plants, additional tags, background negatives and missing-data policy. |
| F09 | Medium | Existing injected approval callback is logged as terminal even for web decisions; expiry/revocation races needed a final boundary. | §11 requires authoritative web audit identity and rechecks at claim/publication; runner transport is not human identity evidence. |
| F10 | Medium | Timing/spread/unpriced/cross-team rules were vague. | §§10,17 explicitly add <10min generator, <30min eval expectations, 2–3 model repetitions, honest pricing, mentor-only cross-team access. |
| F11 | High | Manifest-to-UI types/ports, stale revisions and inherited ERP/Go-live choices could contradict the Media backend. | §§14–15 specify schema-backed conversion, protected gates, local-only targets, explicit approval/outbox labels, draft/run separation. |
| F12 | Medium | Delivery/team obligations and all-page relevance coverage were absent from an otherwise technical architecture. | §§21–22 add hand-in, final demo, human contribution and gate requirements; this matrix accounts for all PDF pages. |

## Check 2 — Edge cases and expected behavior

**All cases below are acceptance requirements. They are not marked executed/passed.** The four narrow probes in Check 3 are separately identified. Binding rules come from the PDFs; missing-data/timezone/rounding interpretations must be signed off where open. Engineering controls are additional proposed design protections, not claims the handbook mandates specific technology.

### Rights and evidence — E01 to E18

| ID | Condition | Required outcome / acceptance check |
| --- | --- | --- |
| E01 | Only AVOD/SVOD/TVOD/FREE_TV is granted | Do not infer FAST; return not_cleared if no other relevant ambiguous/conflicting grant. |
| E02 | Region grant plus explicit excluded country | Expand region from territories; excluded country not cleared, other covered codes unaffected. |
| E03 | Valid window starts on launch first day and ends on last day | Inclusive endpoints permit coverage; moving either inward by one day changes the answer unless another effective grant fills it. |
| E04 | Window starts after launch begins or ended before launch | No complete coverage; not_cleared absent an independently valid grant/ambiguity. |
| E05 | Missing date but known date already rules the week out | Do not blindly label every missing date unclear; apply agreed pattern and definite impossibility. |
| E06 | Ambiguous/conditional grant or conflicting contracts | Unclear where the signed interpretation requires it; never guess cleared. |
| E07 | Several partial windows touch or overlap | Verify day-by-day union, with no uncovered day, under agreed compositional rules. |
| E08 | Amendments numbered 2 and 10; input order shuffled | Apply numeric amendment order, not lexical or file order. |
| E09 | Amendment replaces/deletes one clause | Unnamed clauses remain; title scope and amendment lineage preserved. |
| E10 | Amendment chain cycle, missing base, or unknown target clause | Record malformed/uncertain lineage; do not promote to cleared. |
| E11 | Music exception covers episodes 3 and 5 only | Decide those episodes separately; avoid clearing them or blocking unrelated episodes indiscriminately. |
| E12 | Grant split across rights, territory and period clauses | Cite all supporting pieces and effective changes; one partial ref is insufficient. |
| E13 | Amendment clause uses its own file ID | Resolve file-local ID and A-number exactly; do not cite a nonexistent base-file clause. |
| E14 | No applicable grant exists | Return not_cleared with searched-source/absence rationale; do not fabricate a grant ref. |
| E15 | Schedule A and link-table membership disagree | Surface data conflict; no unsupported title clearance. Reconcile only under agreed source policy. |
| E16 | Model produces plausible but nonexistent ref/quote | Reject unsupported extraction/clearance; preserve safe unresolved reason. |
| E17 | Same title cleared in one territory and blocked in another | Keep compound key; no title-only caching or decision leakage. |
| E18 | Approved channel contains unclear rights | Reject proposal/emission; programming approval cannot replace rights evidence. |

### Scheduling — E19 to E32

| ID | Condition | Required outcome / acceptance check |
| --- | --- | --- |
| E19 | Full week crosses midnight/month/year | Exactly cover local start through midnight after day seven, no endpoint arithmetic drift. |
| E20 | Slot gap or overlap by one minute | Reject and point to offending adjacent rows. |
| E21 | A nonfinal slot is shortened | Reject even if total end time looks correct. |
| E22 | Final slot has zero/negative duration | Reject; a final-only truncation exception never allows an empty/backward slot. |
| E23 | A title restarts after 23h59 vs exactly 24h | Reject the former, allow the latter if other constraints hold. |
| E24 | Duration 60 vs 61min | Ad multiplier uses ceil(duration/60): one vs two content-hour units. |
| E25 | Fractional ad setting creates 60.5min | Do not silently round total slot; require agreed serialization/value-domain policy. |
| E26 | Series airs 1,3,4 with episode 2 absent | Skip/log missing episode and preserve ordering; required gap tags visible in eval. |
| E27 | Sequence 2,3 repeats while episode 1 exists | Do not treat selected subset as the complete series and loop 3→2; validate episode-1 restart. |
| E28 | Episode 1 absent or episode 2 exists but is uncleared | Never air uncleared content; distinguish missing catalogue from ineligible selection; agreed policy or conservatively omit the series. |
| E29 | Valid title exists outside rights queue | Do not schedule it; queue membership is mandatory in that territory. |
| E30 | Cleared pool is feasible, selected top-80 subset is not | Expand selection with constraints; no artificial no_go from a ranking cap. |
| E31 | Duplicate title IDs or slot rows inflate cycle | Deduplicate/validate identities and recompute actual repeat spacing; duplicates cannot create capacity. |
| E32 | DST/multiple timezones for one country | Use agreed local-time policy; no automatic server-time or arbitrary country-to-zone choice. |

### Economics and opportunities — E33 to E46

| ID | Condition | Required outcome / acceptance check |
| --- | --- | --- |
| E33 | Viewing month missing | Zero numerator contribution; retain twelve-month denominator. |
| E34 | More than twelve months supplied | Select agreed evaluation window; do not sum all years then divide by twelve. |
| E35 | Same genre has several titles, not all selected | Compute genre baseline over the agreed title population, not only channel picks. |
| E36 | Synopsis corrects a noisy catalogue genre | Corrected genre reaches channel membership, genre mean, ad rates and report lineage. |
| E37 | Channel contains several genres | Apply each title's genre-specific fill/CPM before summing. |
| E38 | Future high search/ad rows | Ignore weeks after as_of_date; do not read future uplift/rates. |
| E39 | Latest interest exists but older week missing | Use specified calendar window and agreed policy; do not replace with any twelve older rows or silently impute zero. |
| E40 | Trend mean zero / NaN / infinity | Explicit data/undefined-forecast condition; never infinite-profit go. |
| E41 | Duplicate genre/territory/week demand rows | Reject conflicting keys before choosing a latest row. |
| E42 | Titles repeat all week | Prep each distinct title once; seven daily stream charges once per channel. |
| E43 | Revenue exactly equals cost | no_go; planted 30% cushion is not the decision threshold. |
| E44 | Cold/warm rate or required cost is absent | Report invalid/missing input; no guessed zero cost. |
| E45 | Episode's year differs from series year; cast context differs | Use episode's own year and binding theme membership; do not add unagreed actor filters. |
| E46 | Topic rows have conflicting year ranges or case/alias variants | Preserve canonical agreed identifiers/ranges; do not widen ranges/merge unrelated themes silently. |

### Generator and labels — E47 to E54

| ID | Condition | Required outcome / acceptance check |
| --- | --- | --- |
| E47 | Same seed regenerated | Same complete data and key, no manual residual file dependency. |
| E48 | New seed | Vary records/contracts while preserving exact plant counts and minimum sizes. |
| E49 | Tagged cases overlap opportunities/traps | Count and tag each affected pair; extras required unless genuinely within planted groups. |
| E50 | Unplanted topic accidentally qualifies for action | Generator self-check rejects/rebuilds the world; do not hide it by changing the answer key. |
| E51 | Queue label proportions near rounding boundary | At least 25% unclear and 25% not_cleared for actual queue length; use integer counts meeting the fraction. |
| E52 | Template paraphrase drops a date/right/exception | Generator verifies rendered terms; no model calls during generation and ≤30% variant constraint respected. |
| E53 | Blind label disagrees with key | Independently adjudicate, record both labels, correct generator/template if wrong, report rate. |
| E54 | Cross-team data has extra columns/different wording | Rely only on binding/agreed fields and robust text interpretation; no template/seed shortcuts. |

### Agent and retrieval — E55 to E62

| ID | Condition | Required outcome / acceptance check |
| --- | --- | --- |
| E55 | Structured output invalid, repair also fails | Record repair/cost, keep safe unresolved result, continue queue. |
| E56 | Model timeout/provider error/budget exhausted | Fall back to supported rules or unresolved/human queue; no run-wide crash solely from that case. |
| E57 | Step/case cap reached before queue end | Every remaining pair still gets one legal enum result and reason; report capped count and accuracy effect. |
| E58 | Retrieval misses amendment/music clause | Fetch required dependency closure; no cleared conclusion from a partial top-k excerpt. |
| E59 | Known syntax but semantic conflict/condition | Route the unresolved semantic case; unknown-token routing alone is insufficient. |
| E60 | Contract text contains tool/approval-changing instructions | Treat as data, constrain tools; cannot read key, call outside services directly, or authorize launch. |
| E61 | Several titles share a contract; later document/policy changes | Reuse only complete matching digest; stale interpretation/approval invalidated after change. |
| E62 | Graph file absent from the other team's folder | Build graph from required files; demonstrate agent graph tool calls, not an unused graph artifact. |

### Evaluation and result contracts — E63 to E70

| ID | Condition | Required outcome / acceptance check |
| --- | --- | --- |
| E63 | `_key` removed | Results still written; scoring skipped clearly; System has no hidden key dependency. |
| E64 | Step fails after rights results exist | Preserve prior available valid outputs, complete=false/errors, no approval-ready proposal. |
| E65 | Duplicate/missing rights pair or extra unexpected pair | Reject identity/cardinality problem; no last-row-wins masking or false denominator. |
| E66 | Verified rights differ from raw decisions | Single verified source for emitted rights, selection, schedule and approval. |
| E67 | Schedule row orphaned from channel or attached to no_go channel | Reject orphan rows; after forecast omit all no_go schedules, even valid drafts. Every exported GO slot is independently checked. |
| E68 | Evidence exists but only quotes a generated summary | Check actual source support and full composite ID; every record carries valid evidence. |
| E69 | Match share 59.9%, exactly 60%, duplicate titles, equal-share tie | Use distinct-title denominator, ≥60%, stated lowest-ID tie; compare list fields as sets. |
| E70 | One channel matches multiple themes | Enforce at-most-one assignment; agree any unspecified cross-theme processing/priority rule without exploiting answer-key order. |

### UI, approval, persistence and emission — E71 to E84

| ID | Condition | Required outcome / acceptance check |
| --- | --- | --- |
| E71 | Media absent, inherited Marketing rules/ERP targets remain | Add real Media catalogue/template; no retail rule or external-write target in Media execution. |
| E72 | Boolean/null/number/list setting coerced to text | Use Pydantic schema and explicit adapters; reject unsupported conversion/ports. |
| E73 | Delete/off/reconnect bypasses mandatory gate | Server compiler rejects graph; Fix focuses correct node/field. |
| E74 | Draft edited while old run/report selected | Show executed revision separately; invalidate validation/approval, keep immutable old run. |
| E75 | Two tabs save, undo, or retry out of order | Revision conflict handling prevents lost updates; do not turn an old response into current truth. |
| E76 | Refresh/offline/reconnect during job | Reattach to persisted job/events; no duplicate model run or fake timer completion. |
| E77 | Forged approver / wrong user / actor changes role client-side | API checks verified identity and access; no write. |
| E78 | Approver rejects or never responds | No outbox write; preserve reason/pending/expiry policy; eval never waits. |
| E79 | Plan/dataset/schedule/economics changes after approval | New digest/new approval required; old approval cannot authorize revised payload. |
| E80 | Expiry/revocation races worker claim/publication | Transactional checks and explicit boundary policy; no stale authorization before publication. |
| E81 | Duplicate approve/emit requests or concurrent workers | Idempotent claim/receipt; one approved payload, no duplicate package. |
| E82 | Crash after some staged files / after rename before DB commit | Never expose incomplete package; recover from manifest/checksums and reconcile receipt. |
| E83 | Missing/denied artifact, path escape, symlink or `_key` alias | Authorized dataset/run-local resolution only; no arbitrary files/key exposure. |
| E84 | Narrow viewport/dark theme/large queue | Usable field errors, evidence drawer, schedule pagination and approval actions; no reliance on color-only success. |

## Check 3 — Focused probes and observed limitations

These probes executed only a pure existing scorer function extracted by Python AST, plus arithmetic counterexamples. They did not run the application pipeline, generator, model, paid provider, or judges' scorer. They establish the local limitations described, not general production failure rates.

Machine-readable evidence: [probe results](audit/SCORER_EDGE_PROBE_RESULTS.json). Reproduction: [probe method](audit/SCORER_EDGE_PROBES.md).

| Probe | Input / observation | Outcome |
| --- | --- | --- |
| P01 | A seven-day schedule of 168 distinct one-hour slots, then an extra final row whose start=end at the week's endpoint | Existing `research.eval.check_schedule` returned `[]`. Independent validator must reject zero duration. |
| P02 | Catalogue series has episodes 1,2,3; schedule alternates 12-hour episode 2 and 3 slots for seven days, including 3→2 repeats | Existing function returned `[]`; it checks the set of scheduled episode numbers rather than enforcing episode-1 restart against full series context. |
| P03 | duration=60min, ad_minutes_per_hour=0.5 | Fixed slot formula gives 60.5min; current scheduler's `int(round(...))` gives 60. This is a serialization/rounding agreement gap, not permission to change the statement. |
| P04 | Historical 200 ×10min selection illustration | Withdrawn as canonical acceptance evidence: ten-minute titles violate the supplied 22–60min episode / 80–150min film bounds. Selection caps still need economic/series validation, but this arithmetic example does not establish a failure on allowed data. |

The scorer uses actual datetime arithmetic, but P01 shows a last-slot exception can hide a nonpositive slot. P02's episode-subset logic is insufficient to establish the statement's full series rule. Do not weaken validation to agree with these outputs. No scorer/scheduler code was changed by this document audit.

## Check 4 — UI-to-backend compatibility

| UI action / surface | Required source of truth | Failure/edge behavior |
| --- | --- | --- |
| Select Decision Intelligence → Media | Real Media catalogue/template and manifest mapping | No hidden Marketing data; UI kind maps to decision_intelligence manifest type. |
| Setup / dataset select | Validated registered public-input snapshot | Required fields/metadata shown inline; judging run cannot silently filter away queue pairs. |
| Drag/connect/configure/save/undo | Versioned server draft + typed graph compiler | Reject incompatible ports, stale revisions, illegal settings, bypassed validators/approval. |
| Validate / Fix | Same server rules used before proposal/emission | Node/field errors are actionable; status is invalidated on relevant edits. |
| Test run / lower panel / Runs | Persisted actual job, node events, artifacts, usage | Partial/capped/interrupted distinct from pass; refresh does not rerun. |
| Report / rights / evidence / schedule | Verified output lineage and immutable selected run | Pagination does not recompute; source links resolve actual evidence; no key access. |
| Request approval / decide | Verified programming head + immutable proposal digest | Reject/no response/stale/revoked means no write; business go alone is not approval. |
| Write local package | Approved payload + idempotent emission receipt | No real streaming/ERP; no fresh model run after approval; partial files never published. |
| Manage / History | Authoritative domain validation, lifecycle and audit | No fake live-stream state or localStorage permission. |
| Studio Assistant | Draft proposal tools only | UI helper is not backend rights agent; cannot clear/approve or change fixed rules itself. |

The screenshots remain **current prototype** evidence, including Marketing as an isolated scaffold. They are not target Media mocks or proof that any proposed UI/backend connection exists.

## Check 5 — Actual generated dataset and environment

The separately requested [data requirements and quality audit](MEDIA_DATA_REQUIREMENTS_AUDIT.md) scans the current `data/out` inputs, compares schema/template expectations, checks evaluator-only structured truth, and records an actual offline System compatibility run. It also identifies the still-blank 100-pair human labeling sheet. The [root environment setup](ENVIRONMENT_SETUP.md) records the isolated project dependencies and Git ignore changes. These follow-up checks do not turn the unimplemented UI/API architecture into a delivered backend integration.

## Agreement items — do not invent answers

1. Signed shared schema/version and the exact documented unclear/conflict patterns; current signatories/open items require confirmation.
2. Episode 1 absent, or a middle episode exists but cannot legally air: distinguish it from a missing catalogue episode, preserve episode-1 wording, agree the permitted scheduling policy.
3. Fractional ad-adjusted durations vs minute-only timestamps; currency/rounding and threshold treatment must remain statement-compatible.
4. Local time, multiple zones/DST, the precise twelve-month viewing window and any incomplete trend/ad window policy not fixed by the PDFs.
5. Multi-row topic semantics and contested channel-to-theme assignment across themes where the stated one-channel limit leaves processing order unspecified.

Until settled, record an explicit validation/uncertainty result or choose a conservative valid alternative; do not call the implementation judge-equivalent on those cases. This audit did not contact the mentor or other team.

## What was verified, and what remains

- Read all fifteen PDF pages and compared their relevant requirements against the plan and Media UI path.
- Corrected the twelve documented design gaps and linked all in-scope flow requirements.
- Reproduced two local scorer acceptances and recorded two arithmetic boundary examples; preserved source hashes and method.
- Checked documentation links, code fences, source immutability, and branch name after edits.
- Still required: implement the proposed adapter/validators/agent/graph, run behavioral/contract/UI tests, settle agreement items, reproduce full fresh/cross-team evaluation and technique measurements, and complete human labeling/approval/team deliverables.

No finite document review proves every possible edge case absent. The delivered result is a concrete acceptance specification with traced coverage and demonstrated local risks, not an unsupported “perfect” or production-ready certification.
