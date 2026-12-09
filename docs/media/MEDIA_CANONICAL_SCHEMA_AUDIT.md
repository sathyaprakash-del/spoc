# Media data — canonical schema verification

**Current local checkpoint, 9 December 2026:** See the [final implementation report](MEDIA_FINAL_IMPLEMENTATION_REPORT.md) and [machine verification](audit/MEDIA_FINAL_VERIFICATION.json) for shared-template alignment, the connection-form fix, live Kimi 3.1 run and current verification. Earlier counts/planning text below are historical where superseded. The separate connection gate and access-code mechanism have now been removed; Media reuses the Studio email with server-configured local roles.

**Current implementation addendum (9 December 2026):** this document retains its original review evidence and target acceptance requirements. See [current implementation](MEDIA_IMPLEMENTATION.md) and the [live log](MEDIA_IMPLEMENTATION_LOG.md) for changes and executed checks after that review. The original 47/3 canonical audit is historical; the [current recheck](audit/MEDIA_IMPLEMENTATION_CANONICAL_RESULTS.json) is 49 pass / one missing human-label deliverable. Local implementation does not establish hidden-seed, cross-team or human semantic quality.

Completed 9 December 2026 against the organiser's newly supplied version-1 schema. This records the initial official-schema assessment before implementation; the current recheck is linked above. Scope at that time: **verify existing `data/out` only**. No dataset regeneration, dataset edits, backend implementation, schema replacement, commit or push was performed.

## Result and quality assessment

**The existing dataset is suitable for development and testing. No input-data mismatch was found by the executed canonical checks. Full semantic quality and final submission compliance remain unproven.**

The [machine-readable canonical results](audit/MEDIA_CANONICAL_VALIDATION_RESULTS.json) contain **50 checks: 47 pass and 3 fail**. These are check outcomes, not a 94% data-quality score. All three failures concern repository alignment, a human research deliverable, or System output conventions, rather than generated input rows. Checks combine direct canonical scans with prior full-row evidence whose source hashes were reverified. The check count is not a claim to have proved every natural-language requirement.

The canonical reference was [saved unchanged](../references/Statement_7_Media_SCHEMA.md) from the user's Downloads file. Its SHA-256 is `95b28eba328264574dd442959979160669b3ec9dc2da5e1119ffc9754591e0fe`. The statement takes precedence; the supplied schema fills its open choices. Defaults C1–C4 apply because no jointly revised version was supplied. Blank signatory cells do not make the file nonbinding. See [the saved organiser guidance](../references/GRADIENT_SCHEMA_GUIDANCE.md).

## Dataset and evidence inspected

The existing seed-42 dataset has `as_of_date=2026-12-08`; its launch week is 15–21 December. Auditing on the next day does not shift the dataset clock.

| Input | Rows / files |
| --- | ---: |
| titles | 5,000 |
| contracts | 600 rows and 600 Markdown documents |
| title_contracts | 5,225 |
| territories | 15 |
| rights_queue | 1,500 |
| topics | 100 |
| trends_weekly | 78,000 |
| events | 50 |
| ad_demand_weekly | 9,360 |
| costs | 5 |
| viewing_monthly | 900,000 |
| Total CSV rows | 999,855 |

All **616 dataset files**, including evaluator-only key files, matched the SHA-256 inventory captured by the earlier read-only audit. The canonical validator reads `_key` as an auditor, never as part of System execution. The existing offline System was separately run without model calls or actual outbox writes; see its [captured local scorecard](audit/MEDIA_OFFLINE_BASELINE_SCORECARD.md). A local scorecard pass is useful compatibility evidence, not independent truth validation or proof of final judge behavior.

## Canonical rules that passed

| Requirement | Observed evidence |
| --- | --- |
| File layout | Exact required column sets for all 11 CSVs; earlier full-row checks cover logical keys, foreign references, values and date windows. |
| Genres and territories | The official 12 genres and exact 15-country / 6-region mapping pass. |
| IDs and title fields | Required title/series/contract/event/theme ID shapes; years 1950–2025; film/episode duration ranges; 1–4 nonempty cast entries. |
| Synopsis format and genre noise | Sentence-count/plain-text heuristic passes. 500/5,000 catalogue genres differ from evaluator truth: 10%, within the required 8–12%. Semantic clarity and inventedness still need human review. |
| Topics and time series | Unique single-genre topics, valid optional cast members, nonempty valid event topics; complete 52-calendar-week topic/territory and genre/territory grids. |
| Numeric formats | Viewing hours have one decimal; ad fill/CPM have two decimals. True-genre observed-title populations exist in every territory. |
| Contracts and amendments | Relative document paths; heading/Schedule A structure; comma-separated title lists; amendments target originals and repeat original title lists; title links include their amendments. Prior structured-clause rendering checks pass. |
| Closed unclear patterns | All 420 unclear pairs have supported U1–U4 pattern metadata and matched public territory terms: 105 pairs per pattern, above each minimum of 20. This is structured consistency evidence, not a human legal opinion. |
| Label mix | 552 cleared (36.8%), 528 not_cleared (35.2%), 420 unclear (28%): all required minima pass. |
| Wrong-genre theme cases | Each planted theme has at least 3 wrong catalogue genres inside it and at least 3 eligible outside decoys in that territory's queue/year range, as default C4 requires. |
| Planted identity and events | Exactly six opportunities and three traps; one genre per theme, unique territory/genre, no title in two themes; supporting events in the preceding 28 days. |
| Stronger planted economics | Every planted uplift is at least 1.8. Each opportunity's reference pool has at least 30 slot hours and revenue at least 1.3 times cost; each trap has at most 16 slot hours. Prior formula recomputation uses all cleared theme titles and evaluator-only full genre truth; unchanged hashes permit its reuse. |
| Background trends | Every other topic/territory uplift is at most 1.2; every 12-week mean is positive. |
| Tagged cases | Territory split 40 pairs, later window 100, amendment 60, missing-episode 5 series, music-partial 6 series: required minima pass. |
| Model-written clauses | Recorded 0/1,794, below the 30% cap. This is generator metadata/rendering consistency, not independent authorship detection. |
| Existing schedule export | The saved offline results have 528 schedule rows, all belonging to GO channels. |

The six opportunity pools have approximately 110.92–117.18 slot hours, uplift 2.97–3.23, and revenue/cost ratios 38.25–46.16. The three traps have at most 10.29 cleared slot hours. Large margins are compatible with the minimum thresholds but do not establish that unseen data will be equally easy.

## Three observed failures and required action

| Area | Failure | Required follow-up |
| --- | --- | --- |
| Repository schema | `data/SCHEMA.md` differs from the newly supplied official file. The old file's SHA-256 is `b5983d8ac2fc066ca48758390bc90fcd1d55aa40f8d63ab0a46369f29544cd80`. | In a separately authorized change, place the supplied file unchanged at `data/SCHEMA.md`, review the diff and commit it as the organiser requires. This verify-only task saved the reference without replacing or committing the working schema. |
| Blind human labels | Required `research/hand_labels.csv` is absent. The existing 100-row blind sheet has no human labels filled. | A person labels 100 public-input-only pairs, covering every tag and U pattern with roughly a third of each label. Compare only afterward, record disagreements/causes, and fix the generator when truth is wrong. Do not manufacture human review. |
| System evidence conventions | Existing results use bare sources `contracts`, `rights_queue`, `trends_weekly`, `events`, `titles`. Example trend IDs use topic/territory without the required week. | Emit resolvable canonical filenames and IDs. Contract source is `contracts/<id>.md` and its ID is the full clause ref; table sources use `.csv`, with prescribed pipe-separated composite keys. Audit both source and ID, not just suffixes. A local scorer pass does not remove this output-contract failure. |

These failures do **not** justify regenerating the existing input data. They must remain visible as open work rather than being described as completed fixes.

## Earlier warnings superseded by this reference

The earlier audit used the repository's older schema. Under the newly supplied official file:

- The 12 actual genres and 15 actual territories are the required lists; disagreement with an older generator/template pool is a source-alignment/provenance issue, not an input enum failure.
- Comma-separated Schedule A is correct; bullet lists and a literal `## Clauses` heading are not canonical requirements.
- No extra `language` column is required; the canonical schema prohibits extra columns.
- Currency is **USD**. Old INR wording in the architecture or launcher must be corrected; no numeric data conversion was performed or justified.
- `params: {}` is allowed. Additional human-review/provenance fields are not required canonical columns.
- An optional template manifest and the auditor's incomplete synopsis-prefix heuristic are not grounds to reject the dataset. Reproducibility and semantic review remain separate questions.

Historical JSON artifacts are preserved for traceability; their old-schema warnings must not be counted as current canonical input failures.

## Architecture changes carried forward

The [backend plan](MEDIA_BACKEND_ARCHITECTURE.md) must use the official reference after the statement, and explicitly retain these implementation requirements:

1. Use USD; compare economics unrounded, write final amounts with two decimals, keep `revenue > cost` as the general GO test. The 1.3 cushion is a generator guarantee.
2. Apply effective amendments, then exclusion/music → not_cleared, U1–U4 → unclear, a full-week territory FAST grant → cleared, otherwise not_cleared. Defaults include U3, the observed-title denominator, catalogue-gap missing episodes, and queue/territory/year-constrained decoys. Two partial grants must not silently substitute for the canonical full-week grant rule.
3. Preserve exact monthly/weekly windows and value lists; topic is an exact source key, one genre per topic. Handle every allowed public wording on the other team's inputs.
4. Finalize output **after forecast decisions**: retain all considered candidates in channels, export validated schedule rows only for GO channel IDs, and put missing-episode logs in the run record. Validate every exported row.
5. Use canonical evidence filenames/composite IDs, including week/month, effective amendment refs, and no nonapplicable music clause in cleared-key requirements. Verify evidence against the immutable source snapshot.
6. Keep the human-label deliverable, with/without technique evidence, cross-team run and fresh-seed checks as explicit release gates. Do not mark them complete based on a single local scorecard.

## Limits and unverified guarantees

No regeneration or timing/new-seed experiment was run, per the user's instruction. Consequently generator determinism, under-ten-minute generation, and future seeds are not certified. Existing source/template drift remains a reproducibility concern.

No independent person has reviewed inventedness, realistic language, synopsis-to-true-genre correctness, or all semantic rights decisions. The canonical pattern check does not exhaustively prove each U3 different-holder/window condition, absence of every prohibited cause/pattern overlap, every cleared key's minimal effective-reference set, or majority blocked-title reason per trap. These are explicit pending semantic checks, not silently assumed passes. Input-value and structured-render consistency checks cannot replace them.

The saved local System pass covers this one dataset and the existing local scorer; no provider-backed research, other-team data run, secret-seed judge run, authenticated web approval, or implemented Media API/UI integration is established by this audit.

## Reproduce the read-only checks

Run from the repository root using the existing environment:

```powershell
.\.venv\Scripts\python.exe docs/media/audit/MEDIA_CANONICAL_VALIDATOR.py.txt
```

This refreshes only the documentation audit JSON and reads the existing data. It reuses the historical full-row inventory/formula evidence and verifies all 616 source hashes; it does not invoke `make data` or the generator. See [validator source](audit/MEDIA_CANONICAL_VALIDATOR.py.txt), [historical full-row results](audit/MEDIA_DATA_VALIDATION_RESULTS.json), and [historical audit](MEDIA_DATA_REQUIREMENTS_AUDIT.md).
