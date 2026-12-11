# Decision note: check rights with rules over extracted fields, and let a model read only what the rules cannot

Team: <name>  |  Vertical: Media and Entertainment (statement 7)  |  Date: 2026-12-08

Status: final for this hand-in. Rules, the technique ablations, all three rights methods and the model
fallback are measured. The model is DeepSeek-V4.1-Flash-1017 on Azure AI Foundry (the Bedrock and
the first Azure key did not work). An earlier run with NVIDIA Nemotron 3 Ultra gave similar results
(`research/rights_comparison_nemotron.md`): search 98.7% right with 1 wrongly cleared, whole contract
86.0% with 3 wrongly cleared and 17 rate-limited calls. The hackathon models (Claude Sonnet 5.5,
GPT-6.2-Sol) were not reachable, so their accuracy may differ.

## Question

Can we clear FAST rights for about 1,500 title and territory pairs accurately enough for a
programming head to launch channels from the result, with no wrongly cleared pair? Which is
better: a model reading the whole contract, a clause search followed by a model decision, or
rules over fields extracted from the contract?

## Methods compared

| Method | How it works | Cost per run |
|---|---|---|
| A: rules over extracted fields | `parse_contracts` reads each clause (grant, exclusion, music, amendment) into rights, territories and dates; `decide_rights` applies the statement's label rules. No model. | $0, about 1 s |
| B: search, then model decides | Keep only the clauses that name the territory or region, a right, a date, a period, music, episodes, or amendments; the model decides from those and cites clauses. | 450 calls, 235 s |
| C: model reads the whole contract | The model gets the full text of every contract covering the title and decides. | 453 calls, 255 s |

Sample: 150 pairs, stratified by label and case tag (`research/compare_rights.py`).
The use case also has a hybrid: rules first, and a model reads only clauses the rules mark
`unknown` (batched, capped at 40 calls, never cleared on failure).

## Data

Seeds 42 and 7 from our own generator, and one data folder from the other team (seed 42, 5,005
titles, 606 contracts, 1,518 queue pairs) (5,000 titles, about 600 contracts, 1,559 queue pairs,
6 real opportunities, 3 traps, at least 2 pairs for each of the five required tags). The first
run on the other team's data scored 35.1% right and 0 wrongly cleared, because their contracts
spread one grant over three clauses and use other wording. After adding clause parts
(rights, territory, period), conditional grants and their conflict rule the same run scored
100.0% right, 6 of 6 opportunities go, 0 of 3 traps go, and revenue and cost match their key
to the cent. Rules were then tuned on this one folder, so a fresh seed from them is the real test.

## Results

Rights on the 150-pair sample, seed 42 (`research/rights_comparison.md`):

| Measure | A: rules | B: search + model | C: whole contract |
|---|---|---|---|
| Answered | 150 of 150 | 150 of 150 | 150 of 150 |
| Right (three-way) | 100.0% | 99.3% | 99.3% |
| Right, cleared pairs with the key's clause refs | 100.0% | 99.3% | 99.3% |
| Wrongly cleared | 0 | 0 | 0 |
| Model calls | 0 | 450 | 453 |
| Cost (USD) | 0.00 | 0.00 (unpriced) | 0.00 (unpriced) |
| Seconds for 150 pairs (8 in parallel) | 1 | 235 | 255 |

The same three methods on the other team's folder (`research/rights_comparison_otherteam.md`):
rules 100.0%, search 99.3% (0 wrongly cleared), whole contract 99.3% (0 wrongly cleared).

What changed between the first model run and this one (our data, 150 pairs, one answer per pair):

| Change | Search | Whole contract |
|---|---|---|
| First prompt | 92.7% right, 86.7% with refs, 4 wrongly cleared | 89.3%, 82.0%, 5 wrongly cleared |
| Prompt with definitions, steps and a reasoning field; cite music and amendment clauses | 99.3%, 99.3%, 1 wrongly cleared | 100.0%, 100.0%, 0 |
| Plus three answers per pair (cleared only if all agree), cited clauses checked against the contract text, a cleared answer must cite a clause that names FAST, and an explicit conflict check | 99.3%, 99.3%, 0 | 99.3%, 99.3%, 0 |

A fresh sample of 150 pairs (sample seed 2, not used to tune anything) gave: our data search 100.0% and
whole contract 98.7%; other team's data search 100.0% and whole contract 100.0%; 0 wrongly cleared in all four.

On the other team's folder the search step first scored 47.3%, because the clause filter dropped
their licence-period clauses (they carry no territory or FAST word). Keeping any clause with a date,
a right or the word period or territory fixed it (98.7%). The remaining errors in all runs are one or
two pairs: a missed amendment citation, one conflict, one TVOD and FREE_TV grant read as FAST.

Whole queue, rules, seeds 42 and 7: 100.0% right, 0 wrongly cleared, 6 of 6 opportunities go,
0 of 3 traps go. Pass test: PASS.

Robustness of A and the model fallback. We rewrote the grant wording in 518 contracts of seed 42
("grants the Licensee the non-exclusive right to exhibit" became "extends to the Licensee
permission to carry"). Rules alone fell to 44.5% right, with 0 wrongly cleared: unreadable FAST
clauses make a pair `unclear`, never `cleared`. With the model reading only those clauses (21 calls,
204 s) the same data scored 95.9% right, 0 wrongly cleared, 6 of 6 opportunities go, 0 of 3 traps go:
pass test PASS. This is the hybrid the use case runs.

With and without each technique (`research/ablations.md`, seeds 42 and 7):

| Technique | Without it | With it |
|---|---|---|
| Genre from the synopsis (classifier) | genre accuracy 88.9%; channel titles that really fit the theme 87.2% (seed 42), 86.2% (seed 7); theme titles found 93.2% and 90.3% | genre accuracy 99.9%; 99.6% and 100.0% fit; 100.0% found |
| Citing amendment clauses | cleared pairs missing a key clause: 4 (seed 42), 2 (seed 7); rights right 99.7% and 99.9% | 0 missing; 100.0% |
| Trend and ad weeks up to as_of_date (ignore later weeks) | our data: 0 of 6 opportunities go, because the later weeks fall and uplift drops below 1.5; other team's data: no change (it has no later weeks) | 6 of 6 go |
| 24-hour schedule check (go only with a valid schedule) | our data: all 3 traps go, because they look profitable; other team's data: no change (their traps are also unprofitable) | 0 of 3 traps go |

Genre and amendment citing do not change the go and no_go decisions (the 60% match rule absorbs
the genre errors); they change which titles go on the channel, the economics and the clause refs.
The two rules in the last rows decide the outcome on our data.

Fresh seeds (`research/seed_sweep.md`): seeds 201 to 206 from our generator and the other team's
folder all pass the pass test, rights 100%, 0 wrongly cleared.

## Decision

Use A as the decision method and the model only as a fallback for clauses the
rules cannot read, because A is free, reproducible, and failed safe (zero wrongly cleared,
even when its accuracy fell). With the guards, both model methods reach 99.3% with no wrongly cleared pair on both teams'
data, but they need three answers per pair and take about 4 minutes for 150 pairs against 1 second
for rules (a full queue of 1,500 pairs would take about 40 minutes). They are a good second opinion
and the right tool for contracts the rules cannot read, not a replacement. Choose B or C instead if the other team's contracts break the
rules (accuracy under 95% on their data) and the model methods measure at least 95% with no
wrongly cleared pair at a cost the run budget ($2.00) allows. This must be confirmed on the
other team's data.

## Extra: weekly channel outlook

`recommend_outlook` picks the best one-week slot in next month and in next quarter (calendar
windows after the launch week: March and April-June for this data's February launch) for each
theme forecast to trend, using only titles cleared for that exact week and the launch-week
money formulas. It is advice only and not in `results:`; the judged results are
identical with and without it.

Backtest (`make outlook-backtest`, seed 42, six pretend-today weeks, 1,500 series): mean
absolute error of search interest, next quarter: moving average 3.83, fade 3.93, naive 4.96,
damped trend 5.04. No model predicts the random hot weeks in the history (0-5 of 93 found).
We keep `fade` for the outlook because it is within 0.1 of the best error and, unlike the
moving average, keeps a fading spike above normal for its first weeks. We tried the moving
average in the outlook: it forecasts every week at the 12-week mean, so its uplift is 1.0 by
definition, and it recommended no channel at all (only calendar days of lift 1.5 or more could
ever trend). Measured event lift from 43
past events: 1.08, so upcoming events add little on this data. One year of history cannot
show yearly seasons; festivals need the optional calendar setting, whose lifts are assumptions.

A festival calendar of 8 invented recurring days is now set in usecase.yaml. Backtested with
and without it, it raises every model's error (fade: 3.93 to 4.04) and adds false hot weeks
(1 to 319), because the generator plants no festival bumps: the lifts are planning
assumptions the data cannot confirm. In the outlook it lifts 13 more themes into a trending
week, but all are blocked: the rights queue holds about 100 titles per territory, so
unplanted themes have 0-6 matching titles and never reach 24 cleared hours.

With the calendar windows (March, April-June), the outlook recommends no channel on seed 42:
with fade at phi 0.8 today's planted spikes are gone by March, and the 14 themes the calendar
or events lift into a trending week are all blocked by too few cleared titles. That is the
honest result for this data; the rights queue only covers enough titles for the planted themes.

## What failed

- Rules written against our own templates score 100% on our data. That proves little; the
  phrasing stress test shows how far they drop on unfamiliar wording.
- Bedrock and the first Azure key (see the status line). The model methods ran on a different model than the hackathon's, so their accuracy may not carry over.
- The first model prompt was poor: 92.7% and 89.3%, with 4 and 5 wrongly cleared pairs, and 11 cleared pairs missing the music clause the key expects. The fixes are in the table above.

## Open questions

- B and C with the intended models (Claude Sonnet 5.5 or GPT-6.2-Sol) and without rate limits.
- Rules on the other team's contracts, and how many clauses end up `unknown`.
- How many model calls the fallback needs on unfamiliar wording (the cap is 40 calls of 20 clauses).
- Cost per pair of C at full queue size.

### Three-year history and festival themes

The generator now writes 156 weeks of trends with yearly festival bumps before the latest 12
weeks, and a festival theme per festival with titles licensed only around the festival date.
`forecast_trends` defaults to `auto`: with 3+ years it uses `seasonal_fade` (fade times a
season index learned from past years; indexes below 1.15 are ignored as noise), otherwise
fade. Backtest error over the next quarter: moving_avg 3.92, fade 4.01, seasonal_fade 4.06,
but only seasonal_fade finds festival weeks (36 vs 0). On seed 42 the outlook recommends 5
week picks (10s family IN week of 15 Mar, 10s comedy FR, 80s war FR, Priya Sharma war hits FR,
00s comedy SE). The judged scorecard still passes. The seasons are ones we planted, so this
shows the method works, not how real audiences behave.
