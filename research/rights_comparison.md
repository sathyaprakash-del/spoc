# Rights check: three methods compared

- Data: `/Users/x344414/Documents/Codebase/spoc-remote/data/out`, seed 42; sample of 150 rights-queue pairs (stratified by label and case tag, sample seed 1)
- Generated: 2026-12-08 15:14 UTC

| Method | Answered | Right (3-way) | Right with clause refs | Wrongly cleared | Cost USD | Model calls | Seconds |
|---|---|---|---|---|---|---|---|
| rules over extracted fields | 150/150 | 100.0% | 100.0% | 0 | 0.00 | 0 | 1 |
| search for clauses, then model decides | 150/150 | 98.7% | 95.3% | 1 | 0.00 | 150 | 746 |
| model reads the whole contract | 133/150 | 86.0% | 82.7% | 3 | 0.00 | 133 | 916 |

- whole: 17 failed calls; last error: openai:nvidia/nemotron-3-ultra-550b-a55b call failed: RateLimitError: Error code: 429
