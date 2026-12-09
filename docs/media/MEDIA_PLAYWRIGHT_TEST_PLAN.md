# Media Studio — comprehensive Playwright test plan

Created 9 December 2026. Scope: connected Media feature only, from entry through approved local package. Every FL01–FL26 flow and E01–E84 audit scenario is accounted for below. This is a test plan, not a claim that every scenario has passed.

## Execution boundaries

- Reuse the existing dataset. Do not run the generator, create new seeds, modify original data, or copy the answer key into System/API/browser fixtures.
- Test scripts, snapshots, downloads and result JSON stay in ignored `.local-tests/media/`; only plan/report summaries are documentation deliverables.
- Use a separate synthetic local author/head identity for this suite. No external streaming, email, deployment, commits or pushes.
- Exercise actual Edge browser UI against the live local API/worker. Browser-request API guard checks are labeled HTTP, not UI clicks. Artifact assertions independently inspect downloaded actual outputs.
- Controlled UI network failures and injected response states are labeled controlled UI. Supplement domain-boundary, agent and process-recovery cases with local Python tests; a unit pass is not a browser pass.
- Human labeling, generator timing/determinism/fresh seeds, mentor cross-team data, real-provider research and final hand-in remain manual/deferred gates when unavailable or outside current authorization.
- The official schema wins over historical E05/E07 interpretations: missing-date U2 remains unclear, and several partial grants cannot be unioned to clear. Reject fractional-minute schedules explicitly pending an agreed serialization rule.

## Test families and exit criteria

| Family | Required coverage |
| --- | --- |
| Entry/identity | Anonymous, invalid credentials/email/role injection, origin guard, connect/disconnect/session loss, ownership |
| Authoring | Empty state, blank title, save/reload, real two-tab conflict, malformed settings/layout/references, required-stage deletion/Restore, invalidated validation |
| Dataset | Public snapshot registration/counts/clock, missing path, directory escape, key exclusion, malformed row/schema/contract safety |
| Execution | Saved revision, duplicate key, busy worker, persisted events/cursor, reload, cancellation, partial/failure, outage/reconnect |
| Report | Actual queue counts/all candidates, all territory/label filters, pagination/empty/large queue, GO-only schedules, economics details, downloads |
| Evidence | Clause and canonical table IDs, nonexistent source/ref, path/key access denial, modal focus/Tab/Escape/return |
| Approval | Incomplete/NO-GO denial, pending no-write, author and same-email denial, wrong digest, reject/repeat/conflict, exact concurrent approval |
| Local action | Concurrent emit/retry, one checksum-valid package, stale revision, expiry/recovery fixtures, no external action |
| Presentation | All four modes at desktop/tablet/mobile, light/dark, actual visible canvas geometry, errors/no uncaught JavaScript |
| Domain | Rights U1–U4/partial grants/amendments/music, exact calendar/formulas, schedule gap/overlap/repeat/episode/final truncation, provenance/cardinality |

Each executed case records ID, mapped flow/scenario, verification level, status and diagnostic evidence. A failed check is investigated and rerun after fixes. Blocked/deferred requirements stay visible. Exit requires zero unresolved failures in executed checks; remaining unexecuted requirements must be named and cannot be described as full submission readiness.

## Flow inventory

| Flow | Requirement | Verification route |
| --- | --- | --- |
| FL01 | Session and identity | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL02 | Choose Media feature | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL03 | Define use case | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL04 | Register/select dataset | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL05 | Edit blocks, settings, wires and layout | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL06 | Validate and Fix | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL07 | Start dry-run job | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL08 | Load, clean, infer genre and compute KPIs | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL09 | Spot opportunities | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL10 | Parse contracts and build business graph | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL11 | Review uncertain interpretation with agent | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL12 | Decide and verify every rights pair | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL13 | Select channel titles | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL14 | Construct and validate schedule | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL15 | Forecast and decide go/no_go | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL16 | Report, evidence, schedule and export | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL17 | Submit approval proposal | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL18 | Approve, reject, expire, or revoke | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL19 | Emit approved local package | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL20 | History, refresh, cancellation and crashes | Real UI + browser-request API/artifact checks; targeted domain tests where applicable |
| FL21 | Evaluate, with or without key | Actual key-free worker output + separate scorer and failure/partial tests |
| FL22 | Generate truth-first world | Deferred: user forbids data generation |
| FL23 | Blind human labels and reconciliation | Manual: human blind labeling required |
| FL24 | Research and optional-technique ablations | Deferred: real-provider/with-without research not authorized in this test run |
| FL25 | Midpoint, cross-team and fresh seeds | Deferred: new seeds forbidden; mentor dataset not supplied |
| FL26 | Release, hand-in and demo | Manual release gates; no publishing requested |

## Complete scenario inventory

Expected outcomes use the current canonical schema; this inventory retains the audit scenario names for traceability. The final report adds actual test evidence/status rather than silently treating a row as tested.

| Scenario | Input/boundary | Expected outcome / verification route |
| --- | --- | --- |
| E01 | Only AVOD/SVOD/TVOD/FREE_TV is granted | Do not infer FAST; return not_cleared if no other relevant ambiguous/conflicting grant. |
| E02 | Region grant plus explicit excluded country | Expand region from territories; excluded country not cleared, other covered codes unaffected. |
| E03 | Valid window starts on launch first day and ends on last day | Inclusive endpoints permit coverage; moving either inward by one day changes the answer unless another effective grant fills it. |
| E04 | Window starts after launch begins or ended before launch | No complete coverage; not_cleared absent an independently valid grant/ambiguity. |
| E05 | Missing date but known date already rules the week out | Canonical U2: missing date → unclear, even if a known boundary is outside the week; rights unit tests. |
| E06 | Ambiguous/conditional grant or conflicting contracts | Unclear where the signed interpretation requires it; never guess cleared. |
| E07 | Several partial windows touch or overlap | Canonical single full grant required; touching/overlapping partial grants cannot be unioned. Rights unit tests. |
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
| E47 | Same seed regenerated | Same complete data and key, no manual residual file dependency. |
| E48 | New seed | Vary records/contracts while preserving exact plant counts and minimum sizes. |
| E49 | Tagged cases overlap opportunities/traps | Count and tag each affected pair; extras required unless genuinely within planted groups. |
| E50 | Unplanted topic accidentally qualifies for action | Generator self-check rejects/rebuilds the world; do not hide it by changing the answer key. |
| E51 | Queue label proportions near rounding boundary | At least 25% unclear and 25% not_cleared for actual queue length; use integer counts meeting the fraction. |
| E52 | Template paraphrase drops a date/right/exception | Generator verifies rendered terms; no model calls during generation and ≤30% variant constraint respected. |
| E53 | Blind label disagrees with key | Independently adjudicate, record both labels, correct generator/template if wrong, report rate. |
| E54 | Cross-team data has extra columns/different wording | Rely only on binding/agreed fields and robust text interpretation; no template/seed shortcuts. |
| E55 | Structured output invalid, repair also fails | Record repair/cost, keep safe unresolved result, continue queue. |
| E56 | Model timeout/provider error/budget exhausted | Fall back to supported rules or unresolved/human queue; no run-wide crash solely from that case. |
| E57 | Step/case cap reached before queue end | Every remaining pair still gets one legal enum result and reason; report capped count and accuracy effect. |
| E58 | Retrieval misses amendment/music clause | Fetch required dependency closure; no cleared conclusion from a partial top-k excerpt. |
| E59 | Known syntax but semantic conflict/condition | Route the unresolved semantic case; unknown-token routing alone is insufficient. |
| E60 | Contract text contains tool/approval-changing instructions | Treat as data, constrain tools; cannot read key, call outside services directly, or authorize launch. |
| E61 | Several titles share a contract; later document/policy changes | Reuse only complete matching digest; stale interpretation/approval invalidated after change. |
| E62 | Graph file absent from the other team's folder | Build graph from required files; demonstrate agent graph tool calls, not an unused graph artifact. |
| E63 | `_key` removed | Results still written; scoring skipped clearly; System has no hidden key dependency. |
| E64 | Step fails after rights results exist | Preserve prior available valid outputs, complete=false/errors, no approval-ready proposal. |
| E65 | Duplicate/missing rights pair or extra unexpected pair | Reject identity/cardinality problem; no last-row-wins masking or false denominator. |
| E66 | Verified rights differ from raw decisions | Single verified source for emitted rights, selection, schedule and approval. |
| E67 | Schedule row orphaned from channel or attached to no_go channel | Reject orphan rows; after forecast omit all no_go schedules, even valid drafts. Every exported GO slot is independently checked. |
| E68 | Evidence exists but only quotes a generated summary | Check actual source support and full composite ID; every record carries valid evidence. |
| E69 | Match share 59.9%, exactly 60%, duplicate titles, equal-share tie | Use distinct-title denominator, ≥60%, stated lowest-ID tie; compare list fields as sets. |
| E70 | One channel matches multiple themes | Enforce at-most-one assignment; agree any unspecified cross-theme processing/priority rule without exploiting answer-key order. |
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

## Local executable suites

- Existing ten-step happy-path suite: `.local-tests/media/ui_e2e.cjs`.
- Expanded UI/HTTP/artifact suite: `.local-tests/media/extended_e2e.cjs`; per-case results in `extended-results.json`, attempt screenshots/downloads in timestamped ignored folders.
- Supplemental boundary suites: existing block/runner tests and local `test_connected_media.py`, `test_cancellation.py`, plus additional boundary fixtures as findings require.
- Generator-executing `tests/test_generator_and_pipeline.py` is excluded from regression.
- Live execution notes: [implementation log](MEDIA_IMPLEMENTATION_LOG.md). Current implementation: [guide](MEDIA_IMPLEMENTATION.md).

## Executed local checkpoint

All 45 expanded cases passed. Their explicit mappings cover 20 flow IDs and 37 edge-case IDs; these mappings are not a claim that all 84 scenarios were independently exercised in a browser. The final connection-form/rename correction has focused MCP checks after this suite. The 183-test regression includes injected model tests; the separate actual Kimi run/scorecard validates live provider integration. See [final verification](audit/MEDIA_FINAL_VERIFICATION.json) and [the report](MEDIA_FINAL_IMPLEMENTATION_REPORT.md).
