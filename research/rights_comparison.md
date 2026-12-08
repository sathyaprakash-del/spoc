# Rights check: three methods compared

- Data: `/Users/x344414/Documents/Codebase/SPOC/data/out`, seed 42; sample of 150 rights-queue pairs (stratified by label and case tag, sample seed 1)
- Generated: 2026-12-08 12:14 UTC

| Method | Answered | Right (3-way) | Right with clause refs | Wrongly cleared | Cost USD | Model calls | Seconds |
|---|---|---|---|---|---|---|---|
| rules over extracted fields | 150/150 | 100.0% | 100.0% | 0 | 0.00 | 0 | 1 |
| search for clauses, then model decides | 0/150 | 0.0% | 0.0% | 0 | 0.00 | 0 | 1 |
| model reads the whole contract | 0/150 | 0.0% | 0.0% | 0 | 0.00 | 0 | 0 |

- search: 1 failed calls; last error: bedrock:global.anthropic.claude-sonnet-5-5 call failed: PermissionDeniedError: 403 {"Message":"User: arn:aws:iam::682033461256:user/satyaprakash-hackathon is not authorized to perform: bedrock:InvokeM
- whole: 1 failed calls; last error: bedrock:global.anthropic.claude-sonnet-5-5 call failed: PermissionDeniedError: 403 {"Message":"User: arn:aws:iam::682033461256:user/satyaprakash-hackathon is not authorized to perform: bedrock:InvokeM
