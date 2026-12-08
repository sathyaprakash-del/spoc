# Rights check: three methods compared

- Data: `/Users/x344414/Documents/Codebase/spoc-remote/data/out`, seed 42; sample of 150 rights-queue pairs (stratified by label and case tag, sample seed 1)
- Generated: 2026-12-08 16:10 UTC

| Method | Answered | Right (3-way) | Right with clause refs | Wrongly cleared | Cost USD | Model calls | Seconds |
|---|---|---|---|---|---|---|---|
| rules over extracted fields | 150/150 | 100.0% | 100.0% | 0 | 0.00 | 0 | 1 |
| search for clauses, then model decides | 150/150 | 92.7% | 86.7% | 4 | 0.00 | 150 | 70 |
| model reads the whole contract | 150/150 | 89.3% | 82.0% | 5 | 0.00 | 152 | 104 |

