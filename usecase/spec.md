# Use case spec (draft): launch a themed FAST channel from the archive

Statement 7, Media and Entertainment. Decision intelligence. Status: draft for Thursday.

## Who uses it and what they decide

- **Programming head:** approves or rejects each proposed channel. Nothing launches without this approval.
- **Rights and legal team:** reads the rights decision for every title and territory and the clauses behind it.
- **Ad sales:** reads the revenue forecast and the trend and ad demand it rests on.

The decision: for each territory with a trending theme, launch a FAST channel next week (go) or not (no_go), with a 7-day schedule and a forecast.

## Inputs

Tables and documents in the data folder (layout in `data/SCHEMA.md`): titles, contracts (text), title and contract links, territories, rights queue, monthly viewing, topics, weekly trends, events, weekly ad demand, costs, and `meta.json` with `as_of_date`. The answer key is never read by the system.

## Steps and blocks

| # | Stage | Block | Output |
|---|---|---|---|
| 1 | Load viewing and ad demand | `load_kpis` | KPI tables, launch week (as_of + 7, 7 days) |
| 2 | Spot an opportunity | `spot_themes` | themes: topic, territory, genres, years, uplift, events |
| 3 | Clear rights | `parse_contracts`, `decide_rights` | cleared / not_cleared / unclear per queue pair, with clause refs |
| 4 | Build the channel | `infer_genre`, `build_channels`, `schedule_channel` | titles and a continuous 7-day schedule |
| 5 | Forecast | `forecast_economics` | revenue, cost, go / no_go |
| 6 | Approve and launch (dry run) | approval step, `launch_request` | plan, schedule and request files in the outbox |

Every block takes typed input, returns typed output, reads data only through the context, and cites its sources as evidence. The chain is in `usecase/usecase.yaml`.

## Rules the system enforces

- **Unclear never becomes cleared.** Ambiguous wording, a missing date, a conditional grant, a conflict between contracts, or a clause it cannot read gives `unclear`.
- **Exclusions and music exceptions override grants.** Music is decided per episode.
- **Amendments** apply in number order and only to the titles they list.
- **A channel needs at least 24 hours of cleared slots.** Below that a title would repeat within 24 hours, so the channel is no_go.
- **Approval:** a dry run records the approval as pending and writes nothing; a live run asks the programming head (`--no-dry-run --approve ask`).

## Where a model is used

Only where rules cannot decide, and never on a clear case: clauses that mention FAST but match no rule (batches of 20, at most 40 calls per run), and optionally titles whose genre the classifier is unsure about. On a model error, the cap, or no model at all, the clause stays unknown and the pair is `unclear`.

## Outputs

`research/results.json` with `rights`, `channels`, `schedule` and `titles`, each record with evidence; `research/scorecard.md` with the pass test; the outbox files after approval.

## How it is measured

The statement's pass test, computed by `make eval`: at least 95% of rights pairs right (clause refs included for cleared), no wrongly cleared pair among trap titles and tagged pairs, at least 5 of 6 opportunities go and no trap goes, every schedule follows the rules. Also: with and without each technique (`make ablations`), fresh seeds (`make sweep`), the other team's data, and the hand-labelled set (`make labelsheet`, `make labelcheck`).

## Risks and limits

- Rules were written against our own contract wording and one folder from the other team; a new generator seed from them may use wording the rules do not read. The safe failure is `unclear`, not `cleared`, and the model fallback covers it once model access works.
- `conflict` has two readings (see `data/SCHEMA.md`); both give `unclear`.
- No model method has been measured yet (no working model access), so the rules versus model decision in `research/decision_note.md` is provisional.
- A launch is a dry run: the system writes request files only.
