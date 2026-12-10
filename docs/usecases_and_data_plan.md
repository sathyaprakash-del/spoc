# Plan: two use cases, and the data in and out

Status: plan only (nothing in this file is built yet unless it says "built"). Written 2026-12-10.

## 1. What the demo page shows

`agent-dashboard-v1.html` ("FAST channel agent demo") walks through one story in 7 steps, with made-up data and
today = 7 Dec 2026 (launch week 14 to 20 Dec). The steps are the spine of the launch use case:

| # | Step on the page | What it shows |
|---|---|---|
| 1 | Spot the trend | searches vs the 12-week average (uplift), the news event behind it |
| 2 | Search the archive | matching titles by genre and years; "Included: catalogue label was wrong" when the synopsis says otherwise |
| 3 | Check the rights | cleared / not cleared / unclear for FAST in the territory for every launch day, with the clause that decided it (for example `C-0358 §4.1 window starts 2027-01-15, after the launch week`) |
| 4 | Build the 7-day schedule | non-stop for 7 days, no title again within 24 hours, at least 24 hours of cleared programming; missing episodes skipped and logged |
| 5 | Add ad breaks | slot = duration + ad minutes per started hour (a 128-minute film counts as 3 hours: 24 ad minutes, 152-minute slot) |
| 6 | Money check | revenue vs cost, go or no go |
| 7 | Approve and launch | a human approves; the output is a plan, a schedule and a launch request (dry run) |

## 2. Use case A: Archive to FAST launch (the one we run)

Input: `data/out` (the archive and its rights, in the old 11-file format) and `data/out/live` (the live trends). `data/in` was removed; `data/out` is the one folder.
Output: `data/out`, then a launch package for the channels that go.

| Step | Our block(s) | Reads | Built? |
|---|---|---|---|
| 0. Compare the input with the live trends (new) | new block `compare_live_to_input` | `data/out/live` vs the archive | no |
| 1. Spot the trend | `load_kpis`, `spot_themes` | `topics`, `trends_weekly`, `events` in data/out | yes |
| 2. Search the archive | `infer_genre`, `refresh_media_kpis`, `build_channels` | `titles`, `viewing_monthly` | yes |
| 3. Check the rights | `parse_contracts`, `build_media_graph`, `review_contract_clauses`, `decide_rights`, `verify_rights_evidence` | `contracts`, `title_contracts`, `rights_queue` | yes (state and language: step 48) |
| 4. Build the 7-day schedule | `schedule_channel`, `validate_media_plan` | cleared titles | yes |
| 5. Add ad breaks | inside `schedule_channel` (ad minutes per slot), shown as its own step | `costs` | yes (to show as a step) |
| 6. Money check | `forecast_economics`, `finalize_media_outputs` | `ad_demand_weekly`, `costs` | yes |
| 7. Approve and launch | programming-head approval, `launch_request` | the plan | yes (dry run) |

Step 0 compares the two inputs and keeps a list of what it finds, so nothing is lost between them:
- for each live trend: its topic, genre, era and language, how many archive titles match, how many of those are cleared
  for FAST (from the rights answer) and whether a seven-day schedule is possible;
- trends that match nothing in the archive (supply gap) and archive genres with no trend (unused stock);
- the lists we already made: the live trend tables, the regional title list, the rights lists, the answer key. The
  report names each file, its row count and its date, so a run can be traced back.

## 3. Use case B: Trend scout (a separate use case)

Finds the current trends with an agent and MCP servers, and writes `data/out/live`. It does not touch the archive.

| Step | What | Built? |
|---|---|---|
| Discover | Wikimedia top articles (Tamil, Telugu), Google Trends lists | yes (`scout/logic.py`) |
| Evidence | news feeds, Trendzeist (Google Trends and News, MCP), Apify web search (MCP, paid, guarded), Wikipedia and Wikidata | yes |
| Place | state from language, Google Trends by state, state news and state trending lists | yes |
| Explain and label | a model labels category, film relevance, themes, archive genre and years, event kind | yes |
| Check | `check_web_trends` re-checks the numbers, windows, states and sources | yes |
| Write | CSVs in `data/out/live` | yes (CSV job); a `usecase/trend_scout.yaml` that chains the two blocks is not written |

Both use cases are run on demand. Scheduling is not planned now.

## 4. Data in and data out

- `data/out` is the one data folder; `make build-out` rewrites only its trend files from `data/out/live`.
- Today `data/in` holds the old generated archive. Step 47 replaces it with an archive built from the regional lists in
  `data/out/regional` (Tamil, Telugu, Malayalam, Kannada, Hindi; invented titles, cast and companies).
- The output keeps the old 11 files with the same columns, so the validator and the Media Studio accept it:

| Output file | Made from |
|---|---|
| `titles.csv` | `titles_regional.csv` (language, state and the names stay in the regional file, copied beside it) |
| `contracts.csv`, `contracts/C####.md` | `contract_scope.csv` (the text is written in the clause style the parser reads, ending with `## Schedule A: Titles`) |
| `title_contracts.csv` | `title_rights_scope.csv` |
| `rights_queue.csv` | every title for `IN` |
| `viewing_monthly.csv` | generated, `IN` only; state shares in an extra file |
| `ad_demand_weekly.csv` | generated; the validator needs all 12 genres x 15 territories x 52 weeks, so `IN` is the real-looking series and the other 14 are flat |
| `costs.csv`, `territories.csv`, `meta.json` | as now |
| `topics.csv`, `trends_weekly.csv`, `events.csv` | the live trends |
| `_key/answer_key.json` | `data/out/regional/_key/expected_rights.csv` |

- One territory: India (`IN`). Language and state are attributes, kept in extra files because the old columns cannot hold them.
- State-limited rights: the old answer has three labels. A contract limited to Tamil Nadu is labelled `cleared` for India,
  the allowed states are recorded next to it, and step 48 enforces the state at channel level (a Tamil Nadu title may air only
  on a channel for Tamil Nadu). The contract says it plainly ("within the State of Tamil Nadu"); the rights block must learn
  that phrase in step 48.

## 5. The dashboard as a screen

The demo page is a design reference for a launch walkthrough in the Decision console: the same 7 steps, but filled from a
real run (`/api/...`) instead of made-up numbers. Cards for each step, the clause shown with every rights answer, the
7-day grid and the money check. Dates: the page uses Mon 14 to Sun 20 Dec. Our archive's as-of date is Sunday 6 Dec, so
the launch week is Sun 13 to Sat 19 Dec; setting `launch_offset_days` to 8 in `meta.json` would match the page.

## 6. Order of work

1. Step 47: the regional lists become the 11 files (data/in), then `make build-out`.
2. Step 48: the state and language rule (rights block and channel check).
3. Step 0: the comparison block and its report; step 49: how many live themes can launch.
4. Step 50: validate `data/out`, update docs and tests.
5. `usecase/trend_scout.yaml` for use case B.
6. The walkthrough screen in the console.
