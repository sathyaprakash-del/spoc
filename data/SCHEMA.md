# data/SCHEMA.md: Statement 7 (Media), agreed layout

Both Media teams commit this exact file as `data/SCHEMA.md`. The judges score with it. It covers only what the statement leaves open. Anything the
statement fixes (files, columns, labels, economics, schedule rules, pass test) still applies
and cannot be changed here. Where this file and the statement disagree, the statement wins.

Version 1. The file is binding as written. Both teams may switch a "Choice made for you" (last
sections) to its listed alternative together, by Tuesday 8 Dec, 12:00. After that it is frozen.

---

## 1. General formats (from the handbook, restated)

- CSV: UTF-8, header row, comma-separated, text containing commas in double quotes.
- Dates `YYYY-MM-DD`. Weeks are the Monday's date. Months `YYYY-MM`.
- Lists inside a cell are pipe-separated (`a|b|c`). Booleans `true` / `false`. Empty cell = no value.
- Money is in US dollars, no currency symbol, unrounded in files except where stated.
- `meta.json`: `{"statement": 7, "seed": n, "as_of_date": "YYYY-MM-DD", "params": {}}`.
- The launch week is `as_of_date` + 7 days through `as_of_date` + 13 days (7 days, both included).

## 2. Ids

| Entity | Format | Example |
|---|---|---|
| Title | `T` + 4 digits | `T0001` |
| Series | `S` + 3 digits | `S010` |
| Contract (original or amendment) | `C` + 4 digits | `C0081`, `C0412` |
| Event | `E` + 3 digits | `E017` |
| Theme (answer key only) | `TH` + number | `TH1` |
| Channel (system output) | `CH` + 3 digits | `CH001` |
| Topic | its name in `topics.csv`, unique, used as the key; never contains `\|` | `90s space sci-fi` |

## 3. Value lists

- **Genres (12):** `action`, `animation`, `comedy`, `crime`, `documentary`, `drama`, `family`,
  `horror`, `music`, `sci-fi`, `war`, `western`.
- **Territories (15) and regions (6):**

  | territory_code | region |
  |---|---|
  | FR, DE, ES, IT, NL, SE | Europe |
  | GB, IE | UK and Ireland |
  | US, CA | North America |
  | MX, BR | Latin America |
  | AU, JP | Asia Pacific |
  | IN | South Asia |

  Contracts refer to territories only by these codes or these exact region names.
- **Rights types:** `FAST`, `AVOD`, `SVOD`, `TVOD`, `FREE_TV`. Contracts name rights types with these
  words or their full names ("free ad-supported streaming television (FAST)"), except in pattern U4
  (section 7).
- `kind`: `film`, `episode`. `storage_tier`: `cold`, `warm`. `events.kind`: `award`,
  `anniversary`, `sports`, `release`.
- Rights labels: `cleared`, `not_cleared`, `unclear`. Decisions: `go`, `no_go`.
  Trap reasons: `no_fast_rights`, `music`, `window_ended`, or empty.

## 4. Files: agreed details per column

No extra columns in any file.

**titles.csv**
- `series_id` and `episode_no` are empty for films. Episode numbers start at 1 within a series.
- `year`: 1950 to 2025. An episode's year is its own.
- `genre` is the catalogue genre: 8% to 12% of titles carry a wrong one. The synopsis always
  points to the true genre. Every planted theme has at least 3 titles whose catalogue genre is
  wrong, and at least 3 titles outside the theme are wrongly catalogued with the theme's genre.
- `cast`: 1 to 4 invented names, pipe-separated.
- `duration_min`: films 80 to 150, episodes 22 to 60, whole minutes.
- `synopsis`: one to three sentences, plain text, invented.

**contracts.csv and contracts/<contract_id>.md**
- `file` is the relative path, `contracts/<contract_id>.md`.
- `rights_holder` is an invented company name.
- `amends` is the original contract's id for an amendment, empty otherwise. An amendment always
  amends an original, never another amendment.
- `title_contracts.csv` links each title to its original contract(s) and to every amendment of
  them.

**viewing_monthly.csv**
- The 12 calendar months before the month containing `as_of_date`.
- `genre` repeats the catalogue genre from `titles.csv` (it does not reveal the true genre).
- `viewing_hours` >= 0, one decimal place. A month with no row counts as 0.
- "Titles of that genre" in the economics are the titles of that true genre with at least one
  `viewing_monthly` row in that territory. Every true genre has at least one such title in every
  territory, so the mean is never 0 ÷ 0.

**topics.csv**
- One genre per topic, so a theme's `genres` is a one-item list. `cast_member` may be empty; when
  set, it is an invented name from some title's `cast`.

**trends_weekly.csv**
- At least 52 weeks (our generator writes 156, three years), the last being the last Monday on
  or before `as_of_date`, with no gaps. Every topic has a row for
  every territory and week. `search_interest` is a whole number from 0 to 100. Every topic x
  territory has a 12-week mean above 0, so the uplift is always defined.

**events.csv**
- `related_topic` is a topic name that exists in `topics.csv`.
- `description` is invented: no real awards, people, companies or titles.

**ad_demand_weekly.csv**
- The latest 52 of those weeks. Every genre x territory x week has a row. `fill_rate` 0 to 1, two decimals;
  `cpm` in dollars, two decimals.

**costs.csv**
- Exactly these keys: `impressions_per_viewing_hour`, `ad_minutes_per_hour`,
  `prep_cost_per_hour_cold`, `prep_cost_per_hour_warm`, `stream_cost_per_channel_day`.

## 5. Contract format

Wording is free (that is the test); the structure is not.

- First line: a level-1 heading naming the contract, e.g. `# Licence agreement C0081` or
  `# Amendment 1 to C0081`.
- Sections are level-2 headings. Each clause is its own paragraph starting with its number:
  `§2.1 ...` in an original, `A1 §1.1 ...` in an amendment, where `A<k>` is the amendment's
  number for that original (A1, A2, ..., applied in that order).
- The last section is `## Schedule A: Titles`, a comma-separated list of title ids. An amendment
  repeats the title list of the contract it amends.
- Dates inside clauses are written `YYYY-MM-DD`.
- A clause ref is `<contract_id> §n.m`, or `<contract_id> A<k> §n.m` for an amendment clause,
  using the id of the file the clause is in.

**What a contract can say, and how each is read**

| Term | Meaning |
|---|---|
| Grant | Names one or more rights types, the territories (codes or region names) and a window. Grant, territory and window may be in one clause or in separate clauses. |
| Window | Start and end dates, both included. |
| Exclusion | Names territory codes (never region names) where a grant does not apply. Overrides any grant, in this or any other contract (the statement's rule). |
| Music exception | Names a series and its episode numbers (or "all episodes") whose music is not cleared for FAST. Applies in every territory the contract covers, unless the clause names territories. |
| Amendment clause | Either replaces a named clause of the original in full ("Clause §3.1 of C0081 is replaced: ...") or adds a new clause. Applied in amendment-number order. |

## 6. Rights labels: how a pair is decided

For a (title, territory) pair, take every contract linked to the title with its amendments
applied in order. Then, in this order:

1. **not_cleared** if an exclusion in any of these contracts names the territory, or a music
   exception covers this episode in this territory.
2. **unclear** if any of the patterns in section 7 applies to this title and territory.
3. **cleared** if a FAST grant covers the territory and its window covers all 7 launch-week days.
4. **not_cleared** otherwise: no FAST grant, the territory is not covered, or the window misses
   any launch-week day (ended before, ends during, or starts after the week).

The generator never puts a step-1 cause and a section 7 pattern on the same pair, and never gives
a U1, U2 or U4 pair a second, clear FAST grant, so the order only decides U3 (which by definition
also has a grant); it is written down for systems reading the other team's data.

## 7. Unclear patterns (closed list)

Both generators produce only these four. Both systems must recognise at least these.

| Id | Pattern | Example |
|---|---|---|
| U1 | A conditional FAST grant | "FAST rights are granted subject to the Licensor's prior written approval." |
| U2 | A FAST grant with a missing start or end date | "The licence period begins on 2026-01-01." (no end) |
| U3 | Two contracts that conflict: one grants FAST in the territory for the whole launch week; an unrelated contract (not an amendment of it) from a different rights holder also grants the same title's FAST right in that territory, with a window that misses some launch-week day. Never an exclusion: an exclusion makes the pair not_cleared. | C0081 grants FAST in Europe through the launch week; C0233 grants FAST in FR for T0001 with a window that ends before it |
| U4 | A grant whose rights type cannot be told apart from AVOD | "The Licensee may offer the titles free to viewers with advertising." (no "FAST", no "channel") |

## 8. Clause refs in the answer key

- **cleared:** the clauses in effect that state the FAST right, the territory coverage and the
  window, plus any amendment clause that changed one of them. A replaced clause is not listed;
  the amendment clause that replaced it is. If one clause states several of these, it is listed
  once. A music exception that does not cover the title is not listed.
- **not_cleared:** the clause causing it (the exclusion, the music exception, or the window that
  misses the week). Empty when no contract grants FAST at all.
- **unclear:** the clause(s) showing the pattern.

The pass test compares refs only for cleared pairs; the rest are for evidence.

## 9. Planted cases: what the generator guarantees

Sizes are the statement's, as minimums (handbook 5.2): 5,000 titles, about 600 contracts, 15
territories, about 1,500 rights-queue pairs, about 100 topics, 52 weeks (trends: 156, three
years, with yearly festival bumps before the latest 12 weeks), about 50 events.

- **Answer key** (`_key/answer_key.json`): `themes` holds exactly the 9 planted themes; `titles`
  covers every title in the rights queue; `clause_refs`, `tags` and `genres` are JSON lists, and
  tag values are the case names (`territory_split`, `window_later`, `amendment`,
  `missing_episode`, `music_partial`).
- **Label mix in the rights queue:** at least 25% `unclear`, at least 25% `not_cleared`, at least
  30% `cleared`. Every U1 to U4 pattern appears at least 20 times.
- **Tags, minimum counts:** `territory_split` 20 pairs, `window_later` 20, `amendment` 30,
  `missing_episode` 5 series, `music_partial` 5 series.
- **No two planted themes** share a territory and genre, and no title belongs to two planted
  themes.
- **The reference channel** for a planted theme is all its cleared titles.
- **6 opportunities:**
  - uplift of at least 1.8 in the theme's territory
  - the reference channel has at least 30 hours of slots
  - its revenue is at least 1.3 x its cost, both computed with the statement's formula
  - one event with `related_topic` = the topic, in that territory, within the 28 days before
    `as_of_date`.
- **3 traps:**
  - one each for `no_fast_rights`, `music` and `window_ended`
  - uplift of at least 1.8
  - the reference channel has at most 16 hours of slots, and most of its blocked titles fail for
    the trap's reason
  - an event, as for opportunities.
- **Everything else:** every other topic x territory has an uplift of at most 1.2. Events for
  topics that are not planted are allowed (decoys) but never come with a trend.
- **Model-written text** is at most 30% of contract clauses. The generator checks that every
  contract still states its structured terms, including every episode number in a music
  exception, and fails if one does not.
- `make data` runs in under 10 minutes.

## 10. System output conventions (results.json)

- **rights:** one record per rights-queue pair; `rights` is a rights label; `clause_refs` a list.
- **channels:**
  - one record per candidate theme the system considered, including no_go ones
  - `theme` is a display name; `topic` is the exact topic name from `topics.csv`
  - `title_ids` is a list
  - `revenue` and `cost` are in dollars, compared unrounded and written with two decimals.
- **schedule:**
  - `start_ts` and `end_ts` are `YYYY-MM-DDTHH:MM` in the territory's local time
  - the last slot ends at `YYYY-MM-DDT00:00` on the day after the launch week
  - a missing episode is logged in the run record, not in results.json.
- **Evidence ids:**

  | Source | id |
  |---|---|
  | `contracts/<id>.md` | the clause ref, e.g. `C0081 §2.1` |
  | `titles.csv` | `title_id` |
  | `viewing_monthly.csv` | `title_id\|territory\|month` |
  | `trends_weekly.csv` | `topic\|territory\|week` |
  | `ad_demand_weekly.csv` | `genre\|territory\|week` |
  | `events.csv` | `event_id` |

## 11. Hand-labelled set

100 rights-queue pairs, chosen to include every tag and every unclear pattern, with roughly a
third of each label. The labeller sees only what the system sees. File:
`research/hand_labels.csv` with `title_id, territory, human_label, human_clause_refs,
generator_label, agree, cause`.

## 12. Sign-off

| Role | Name | Date |
|---|---|---|
| Media team A | | |
| Media team B | | |
| Mentor (told of any change) | | |

## 13. Choices made for you

The statement can be read more than one way on the points below, so this file picks one: the
**Default**. Build to the default.

- To switch a choice to its **Alternative**, both teams on this statement must agree. Write the
  change into this file, in every section it touches, raise the version number, and both teams commit the same file by
  **Tuesday 8 Dec, 12:00**. Tell your mentor.
- If the two teams don't both agree, the default stays.
- Only the listed alternative can be chosen. For anything else, ask your mentor.
- A statement with only one team: that team may switch on its own, and writes the change here by
  the same deadline.
- After the deadline this file is frozen, and the judges score with it.

**C1. U3, conflicting contracts**
- Default: two rights holders grant the same FAST right for the title and territory, with windows that disagree: unclear.
- Alternative: drop U3; only U1, U2 and U4 are planted (update sections 7 and 9 to match).

**C2. "Titles of that genre" in the economics**
- Default: titles of that true genre with at least one `viewing_monthly` row in the territory.
- Alternative: every title of that true genre, with 0 for each missing month.

**C3. Missing episode**
- Default: the episode is absent from `titles.csv` (a gap in `episode_no`).
- Alternative: the episode is in `titles.csv` but absent from the rights queue.

**C4. Wrong-genre decoys**
- Default: the 3 decoy titles outside a theme are rights-queue pairs in the theme's territory with a year in its range.
- Alternative: any title, anywhere.

**Fixed by the organisers** (how the judges score; not open to change):

- Schedule rows are written only for go channels, and every schedule row written is checked against the schedule rules.

## Festival themes (weekly outlook)

For each invented festival in `SEASONS` (data/generate.py) the generator picks one decade
topic and territory, gives it a stronger yearly bump in the trend history, and adds about 30
hours of its titles to the rights queue with a contract that licenses them only for the
days around the festival's next date. At the launch week those pairs are `not_cleared`
(window later), so the answer key and judged checks treat them like any other pair; at the
festival week they are cleared, which is what the weekly outlook recommends. A festival is
skipped when its genre and territory belong to a planted theme. Its own random generator
keeps the rest of the data the same.
