# Data schema: statement 7, Media and Entertainment: launch a themed channel from the archive

Agreed by: <team A> and <team B>  |  Date: 2026-12-07  |  Version: 1

Both teams on this statement generate data in exactly this layout, so either
team's system runs on the other team's data, and judges can swap them. Change it
only by agreement of both teams, and bump the version. Where this file and the
statement page differ, the statement wins.

Conventions (all statements): CSV is UTF-8 with a header row, comma separated;
dates `YYYY-MM-DD`; weeks are the Monday's date; months `YYYY-MM`; lists inside a
cell are `|` separated; an empty cell is null. Money values are INR.

## Files

| Path in DATA_DIR | Rows / files | What one row or file is |
|---|---|---|
| `titles.csv` | 5,000 | one film or one episode |
| `contracts.csv` | ~600 | one contract file (a base contract or an amendment) |
| `contracts/<contract_id>.md` | ~600 | the contract text |
| `title_contracts.csv` | links | a title covered by a contract (also by an amendment) |
| `territories.csv` | 15 | a territory and its region |
| `rights_queue.csv` | ~1,500 | a (title, territory) pair a channel may use |
| `viewing_monthly.csv` | per title and territory, 12 months | viewing hours in one month |
| `topics.csv` | ~100 topics | what a topic means: genre, years, cast member |
| `trends_weekly.csv` | 100 topics x 15 territories x 52 weeks | search interest in one week |
| `events.csv` | ~50 | an award, anniversary, sports or release event |
| `ad_demand_weekly.csv` | 10 genres x 15 territories x 52 weeks | fill rate and CPM in one week |
| `costs.csv` | 5 | one cost setting |
| `meta.json` | 1 | statement, seed, as_of_date, params (below) |
| `_key/answer_key.json` | 1 | the truth; never read by the system |

## Tables

Binding columns come from the statement page and cannot change. Agreed extra
columns are the ones both teams added. A system may rely only on binding columns
and agreed extras.

### `titles.csv`

| Column | Type | Binding? | Description |
|---|---|---|---|
| `title_id` | string | binding | unique id |
| `series_id` | string | binding | empty for films |
| `episode_no` | int | binding | empty for films |
| `kind` | enum: `film`, `episode` | binding | |
| `year` | int | binding | an episode's own year |
| `genre` | enum: see below | binding | catalogue value, sometimes wrong |
| `cast` | list (`\|`) | binding | |
| `duration_min` | int | binding | |
| `synopsis` | text | binding | the true genre can be read from it |
| `storage_tier` | enum: `cold`, `warm` | binding | |
| `language` | enum: Hindi, Tamil, Telugu, Malayalam, Bengali, Kannada, Marathi, Punjabi | agreed extra | |

### `contracts.csv`

| Column | Type | Binding? | Description |
|---|---|---|---|
| `contract_id` | string | binding | unique id |
| `rights_holder` | string | binding | |
| `file` | path | binding | relative to DATA_DIR, `contracts/<contract_id>.md` |
| `amends` | contract_id or empty | binding | the base contract an amendment changes |

### `title_contracts.csv`

| Column | Type | Binding? | Description |
|---|---|---|---|
| `title_id` | string | binding | |
| `contract_id` | string | binding | base contract, or an amendment that covers the title |

### `territories.csv`

| Column | Type | Binding? | Description |
|---|---|---|---|
| `territory_code` | ISO 3166 alpha-2 | binding | |
| `region` | string | binding | a contract may grant a whole region |

### `rights_queue.csv`

| Column | Type | Binding? | Description |
|---|---|---|---|
| `title_id` | string | binding | |
| `territory` | territory_code | binding | |

### `viewing_monthly.csv`

| Column | Type | Binding? | Description |
|---|---|---|---|
| `title_id` | string | binding | |
| `genre` | enum | binding | the catalogue genre of the title (may be wrong) |
| `territory` | territory_code | binding | |
| `month` | `YYYY-MM` | binding | the 12 months before the month of as_of_date; a missing month counts as 0 |
| `viewing_hours` | number | binding | |

### `topics.csv`

| Column | Type | Binding? | Description |
|---|---|---|---|
| `topic` | string | binding | a topic with several genres has one row per genre |
| `genre` | enum | binding | one of the genre values |
| `year_from` | int | binding | included |
| `year_to` | int | binding | included |
| `cast_member` | string | binding | the person behind the topic, or empty |

### `trends_weekly.csv`

| Column | Type | Binding? | Description |
|---|---|---|---|
| `topic` | string | binding | |
| `territory` | territory_code | binding | |
| `week` | date (Monday) | binding | 52 weeks. Weeks after as_of_date's week can be present and must be ignored |
| `search_interest` | int 0 to 100 | binding | |

### `events.csv`

| Column | Type | Binding? | Description |
|---|---|---|---|
| `event_id` | string | binding | |
| `date` | date | binding | |
| `territory` | territory_code | binding | |
| `kind` | enum: `award`, `anniversary`, `sports`, `release` | binding | |
| `description` | text | binding | |
| `related_topic` | string | binding | a topic name, or empty |

### `ad_demand_weekly.csv`

| Column | Type | Binding? | Description |
|---|---|---|---|
| `genre` | enum | binding | |
| `territory` | territory_code | binding | |
| `week` | date (Monday) | binding | 52 weeks; weeks after as_of_date's week can be present and must be ignored |
| `fill_rate` | number 0 to 1 | binding | |
| `cpm` | number | binding | INR per 1,000 impressions |

### `costs.csv`

| key | Meaning |
|---|---|
| `impressions_per_viewing_hour` | ad impressions per viewing hour |
| `ad_minutes_per_hour` | ad minutes added per started hour of content |
| `prep_cost_per_hour_cold` | INR per content hour, cold storage |
| `prep_cost_per_hour_warm` | INR per content hour, warm storage |
| `stream_cost_per_channel_day` | INR per channel and day |

## Enums

| Name | Values |
|---|---|
| genre | `sci-fi`, `drama`, `comedy`, `thriller`, `romance`, `action`, `horror`, `family`, `devotional`, `documentary` (Team A; Team B to confirm their list, a system must not rely on this list) |
| rights type | `FAST`, `AVOD`, `SVOD`, `TVOD`, `FREE_TV` |
| expected_rights | `cleared`, `not_cleared`, `unclear` |
| trap_reason | `no_fast_rights`, `music`, `window_ended`, or empty |
| decision | `go`, `no_go` |
| tags | `territory_split`, `window_later`, `amendment`, `missing_episode`, `music_partial`; agreed extras: `ambiguous_grant`, `missing_date`, `conflict` |

## Documents

`contracts/<contract_id>.md`: file name is `<contract_id>.md`. Built from the pool in
`data/templates/contracts.json` (Team A). Layout both teams follow:

```
# <heading with the contract id>
Rights holder: <name>
... free text (recitals, signing date) ...
## Clauses
§1.1 <clause text>            (an amendment's clauses are "A<k> §1.1 <text>")
§1.2 <clause text>
## Schedule A: Titles
- <title_id>                  (one per line; the final section)
```

- A clause ref is `<contract_id> §n.m`, or `<contract_id> A<k> §n.m` for an amendment clause.
  The contract id is the id of the file the clause is in.
- A clause may be one line. Dates are written either `2026-01-31` or `31 January 2026`
  (Team A); a system must read both. A region name covers every territory_code with that
  region in `territories.csv`; an exclusion names territory codes.
- An amendment is its own file with its own `contract_id`, `amends` set to the base
  contract. Its clauses are numbered `A<k> §1.m` where `<k>` is the amendment number.
  An amendment clause either replaces a named base clause ("Clause §1.2 of <base> is
  replaced ... : <new text>"), deletes it ("Clause §2.1 of <base> is deleted"), or adds a
  clause ("The following new clause is added to <base>: <new text>"). Amendments apply in
  amendment-number order, only to the titles in the amendment's own Schedule A.
- A music clause says that music in a scope (`the Titles`, `episodes 3, 5 and 7 of series
  S012`, or listed title ids) is not cleared for FAST, in all territories or in named ones.

## meta.json params

| Param | Type | Meaning |
|---|---|---|
| `as_of_date` | date | top level of meta.json, not inside params |
| `launch_offset_days` | int | the launch week starts `as_of_date` + this (7) |
| `launch_days` | int | length of the launch week (7) |
| `currency` | string | `INR` |
| `genres` | list | the genre values (Team A) |
| `schema_version` | int | 1 |

The launch week is `as_of_date + 7` to `as_of_date + 13`, both included.

## Rights label (from the statement, written out so both generators agree)

For a (title, territory) pair, using effective clauses (base clauses with amendments applied):

1. `not_cleared` if an exclusion names the territory (for FAST or for all rights), or a
   music clause covers the title in the territory. Exclusions and music clauses override grants.
2. `unclear` if two exclusive FAST grants from different rights holders both reach the
   launch week for the territory (conflict).
3. `cleared` if complete FAST grants (start and end both given) for the territory together
   cover every launch-week day. Windows include both dates.
4. `unclear` if no complete grant covers the week, but there is (a) a FAST grant with a
   missing start or end that the known date does not rule out, or (b) an ambiguous grant
   (no named right: "digital platforms", "streaming services", "any electronic means")
   whose dates cover the whole week.
5. Otherwise `not_cleared` (no contract grants FAST for those days, including a window that
   ends before the week, starts after its first day, or covers only part of it).

Unclear patterns (statement: both teams list theirs), agreed after running each team's system
on the other's data:

- ambiguous grant: the right is described without naming FAST ("digital platforms", "free to
  viewers with advertising, in a form to be agreed");
- missing date: a start or end date is "to be agreed" and the known date does not rule the grant out;
- conditional grant: FAST is granted "subject to the Licensor's prior written approval";
- conflict: (Team A) two exclusive FAST grants from different rights holders both reach the
  week; (Team B) two contracts grant FAST in the territory, one covers the week and the other
  does not (for example it ended). A system treats both as `unclear`.

A grant can be written in one clause (rights, territory and dates together) or spread over
three clauses of one contract (Team B: a rights clause, a territory clause, a period clause).
For the spread form the cited clauses of a cleared pair are all three. A `window_partial`
grant (covers only part of the launch week) is `not_cleared`.

`clause_refs` for a `cleared` pair: every clause that grants the territory, FAST and the
window (the amendment clause when an amendment replaced or added it), plus amendment
clauses that changed a grant, exclusion or music clause touching the pair, plus music
clauses of the covering contracts that name the title's series or all titles. A system
may cite more clauses than the key; the pass test only asks that the key's clauses are
included.

## Economics definitions (where the statement leaves room)

- "Titles of that genre in a territory", for the genre mean: the distinct `title_id`s that
  appear in `viewing_monthly.csv` for the territory and whose true genre is that genre.
  Mean monthly hours = sum of `viewing_hours` / (12 x that count).
- Trend uplift: the topic's search interest in the last week starting on or before
  `as_of_date`, divided by the mean of that week and the 11 before it.
- Latest week of fill rate and CPM: the last week starting on or before `as_of_date`.
- Slot minutes = `duration_min` + `ad_minutes_per_hour` x ceil(`duration_min` / 60).
- "At least 24 hours of slots": the slot minutes of the channel's titles, each counted once,
  add up to at least 1,440. A schedule can then repeat the titles in a fixed order without
  starting any title within 24 hours of its previous start.
- Schedule timestamps are local time of the territory, written `YYYY-MM-DDTHH:MM`, from
  the launch week's first day 00:00 to the day after its last day 00:00.

## Answer key

Record types, id fields and expected fields. `results.json` uses the same record
types and id fields, plus the predicted fields and `evidence`.

| Record type | Id fields | Expected fields | In scope |
|---|---|---|---|
| `rights` | `title_id`, `territory` | `expected_rights` (enum), `clause_refs` (list), `tags` (list) | every pair in the rights queue |
| `themes` | `theme_id` | `territory`, `trigger_topic`, `genres` (list), `year_from`, `year_to`, `expected_decision`, `trap_reason` | the 6 real opportunities and the 3 traps |
| `titles` | `title_id` | `true_genre` | every title in the rights queue |

`results.json` carries `rights` (field `rights` holds the label), `channels`
(`channel_id`, `territory`, `theme`, `topic`, `title_ids`, `decision`, `revenue`, `cost`),
`schedule` (`channel_id`, `start_ts`, `end_ts`, `title_id`) and, optionally, `titles`.

## What is planted

| Pattern | How many per seed | Decoy for it |
|---|---|---|
| Real opportunities (uplift >= 1.5, >= 24 h of cleared slots, revenue >= 1.3 x cost) | 6 | Titles with a wrong catalogue genre, and titles one year outside the range |
| Traps: trending, but rights block it | 3 (one each: `no_fast_rights`, `music`, `window_ended`) | They look profitable; only a few titles are cleared (< 24 h of slots) |
| Near misses: topics with uplift 1.3 to 1.42 | 4 | Not trending enough |
| `territory_split`, `window_later`, `amendment`, `music_partial` | >= 2 pairs each (Team A plants many) | |
| `missing_episode`: a series with a gap | episodes on both sides of the gap in the queue | |
| Unclear pairs (ambiguous grant, missing date, conflict) | >= 25% of the queue | Missing-date grants the known date rules out (not_cleared) |
| `not_cleared` pairs | >= 25% of the queue | Retention clauses ("retains FAST rights ... unless a separate grant") that do not remove a grant |

## Open items (settle with the other team, then bump the version)

- Genre list and the genre error rate in `titles.csv`.
- Whether `Schedule A` is also in amendments (Team A: yes, it lists the titles the amendment changes).
- How a theme's `genres` are written when a topic has several genre rows (Team A: one row per genre, the same years).
- The two readings of `conflict` above: both are `unclear` in both teams' systems, but each
  generator only plants its own. Agree whether a generator may plant the other's.
