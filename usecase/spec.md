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

## Live trend data from the web (blocks built, pipeline next)

Only trends and events are collected live. Titles, contracts, rights, viewing, ad demand and costs
stay as generated static data.

Built:

- `data/out/live/spoc.duckdb` (`make db`): the dataset in one DuckDB file; the weekly tables keep the latest
  23 weeks; the scout's tables (`trends_live`, `events_live`, `trend_sources`, `scout_runs`) survive
  a rebuild. A use case can run from it: `--data-dir data/out/live/spoc.duckdb`.
- `scout/web.py`: the safe web layer. https only, domains from `config/scout_sources.yaml`, a cap on
  requests and page size, every response cached under `runs/scout/raw` so a run can be replayed.
  Pages and feeds go through the `mcp-server-fetch` MCP server (it obeys robots.txt); Wikimedia's
  documented APIs go direct with an identifying User-Agent, because Wikimedia's robots.txt shuts
  generic crawlers out of /api/.
- `ctx.tools` (a new, optional field on `BlockContext`) carries tools the runner builds from the
  use case's `tools:` list: `read_feed`, `fetch_page`, `wikipedia_article`, `wikipedia_weekly_views`.
- Block `collect_web_trends`: an agent reads Indian news feeds and finds trending topics and dated
  events. It never writes a number: weekly interest is Wikipedia page views fetched by the block's
  own code and scaled 0-100. An event is kept only if its source URL is one a tool returned.
- Block `check_web_trends`: an independent rules check (23 consecutive complete weeks, interest
  matches the views, sources on allowed domains, events dated inside the window and tied to a
  topic that passed). Spikes are warnings.

Known limits:

- Page views are per language edition, not per country: a proxy for India, labelled in every row.
- DuckDuckGo's search MCP server is blocked by bot detection from this machine and Google News RSS is
  disallowed for autonomous fetching, so discovery uses publisher RSS feeds that allow bots.
- Next: the "Trend scout (India)" use case file that chains collect, check and a publish step into
  `trends_live` / `events_live`, then hands the live rows to the Archive to FAST use case.


## Trends tables (CSV first): Tamil and Telugu, last 10 days

`make trends` writes `data/db_data/`: `trend_topics`, `trend_observations`, `trend_sources`, `trend_events`
and `trend_snapshots`. The logic is `scout/logic.py` (no network); `scout/trends.py` connects it to the web,
Trendzeist, Apify and the model; the blocks `collect_web_trends` and `check_web_trends` use the same logic.

- A trend is a Wikipedia article whose views rose at least 50% over the 10 days before. Its state comes from
  independent signals (`scout/signals.py`): language, Google Trends interest by state, a state "trending
  now" list, a state news section. A state is named only at confidence 0.70.
- Evidence that explains a trend: news headlines, Google News, a web search, a Wikidata date, a Google
  trending list. A Wikipedia intro is context only.
- Google Trends and Google News are read through Trendzeist, an unofficial library. They are optional
  (`--no-trendzeist`) and labelled unofficial in `trend_sources`. Google can refuse requests (HTTP 429); the
  job waits once, then skips the state lookups for the rest of the run, and a rerun resumes from the cache.
- Paid calls (Apify web search) are limited to 15 per run and $0.50, and stop at 90% of the monthly cap.
- Not scheduled: run it on demand or from a use case.


## data/out is the one data folder

Everything the pipeline reads is in `data/out`: the archive (`make regional-build`, from the lists in
`data/out/regional`), the live trends and database (`data/out/live`, from `make trends` and `make db`) and the
trend files built from them. `make build-out` (`scout/build_out.py`) rewrites only `topics.csv`,
`trends_weekly.csv` (real interest for IN, a flat synthetic series for the other 14 territories), `events.csv`,
`topic_region.csv`, `build_report.json` and the live part of `meta.json`, in place, after the validator passes
on a copy. The archive and `live/` are never touched by it. See `data/out/README.md`.
