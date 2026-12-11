# Statement 7: launch a themed FAST channel from the archive

Question: which archive titles may run on a FAST channel in each territory next week, and
which trending themes are worth launching as channels? Nothing launches without the
programming head's approval; the outbox gets files only.

## Chain (`usecase.yaml`)

| Step | Block | Stage | What it does | Method |
|---|---|---|---|---|
| trend_gate | `check_trend_run` | 1 | stops the run unless the Trends finder run (trend_run.csv) was checked and built, in order, and is not too old | rules |
| kpis | `load_kpis` | 1 | KPI tables: viewing by genre and month, latest ad fill and CPM, trend uplift; works out the launch week | SQL |
| genres | `infer_genre` | 4 | real genre from the synopsis (the catalogue genre is sometimes wrong) | naive Bayes learned from the catalogue; optional model for unsure titles |
| themes | `spot_themes` | 2 | trending topics (uplift >= 1.5) with genres, years, events, ad demand | rules |
| contracts | `parse_contracts` | 3 | contract text into typed clauses (grant, exclusion, music, amendment) | regex rules; a model reads only clauses the rules cannot (batched, capped) |
| rights | `decide_rights` | 3 | cleared / not_cleared / unclear for every queue pair, with clause refs | rules, never cleared when unsure |
| channels | `build_channels` | 4 | cleared titles that fit each theme | rules |
| schedule | `schedule_channel` | 4 | continuous 7-day schedule, no title restarting within 24 h | rules |
| forecast | `forecast_economics` | 5 | revenue, cost, go / no_go | fixed formula |
| approval | (approval step) | 6 | programming head approves | dry run: recorded as pending |
| launch | `launch_request` | 6 | plan, schedule and request files to the outbox | outbox only |

`results.json` carries `rights`, `channels`, `schedule` and `titles`.

## Commands

```bash
make regional-data && make regional-build && make build-out   # the data and the trend files (make trends first for live trends)
make eval DATA_DIR=data/out           # results.json + scorecard.md (pass test from the statement)
make demo DATA_DIR=data/out           # dry run, prints the launch request summary
make labelcheck DATA_DIR=data/out     # disagreement rate of the hand labels vs the key
make check                            # format, lint, types, tests
```

## Where the model is used (and the cap)

Only where the rules cannot decide, never for the final label of a clear case:

- `parse_contracts` (`use_model: true`): a clause that mentions FAST but matches no rule is
  sent to the model in batches of 20, at most 40 calls per run. On a model error or when the
  cap is reached the clause stays `unknown`, and `decide_rights` then never returns `cleared`
  for a pair that has one.
- `infer_genre` (`use_model: false` by default): titles the classifier is unsure about.

Without `MODEL_PROVIDER` the run is offline and uses rules only.

## Studio front end

The Studio runs this use case through the Media API (`make media-api`, `make ui`).

## Status

Done: data, generator, key, blocks, chain, eval, demo, spec draft
(`spec.md`). Passes the pass test on 8 seeds of our generator and on the other team's folder.
Hand-labelled set: 100 pairs labelled blind from the contract text by an AI reader (not a human): 0 disagreements with the generator (`research/testset/disagreements.md`). Open: a human check of that set, the model methods of the rights comparison (no
working model access yet), and a fresh seed from the other team's generator.
