# Rights check: three methods compared

- Data: `/private/tmp/otherteam`, seed 42; sample of 150 rights-queue pairs (stratified by label and case tag, sample seed 1)
- Generated: 2026-12-08 17:32 UTC

| Method | Answered | Right (3-way) | Right with clause refs | Wrongly cleared | Cost USD | Model calls | Seconds |
|---|---|---|---|---|---|---|---|
| rules over extracted fields | 150/150 | 100.0% | 100.0% | 0 | 0.00 | 0 | 1 |
| search for clauses, then model decides | 150/150 | 99.3% | 99.3% | 0 | 0.00 | 450 | 253 |
| model reads the whole contract | 150/150 | 99.3% | 99.3% | 0 | 0.00 | 451 | 267 |

