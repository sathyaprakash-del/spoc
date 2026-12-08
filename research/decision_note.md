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
| B: search, then model decides | Keep only the clauses that name the territory or region, FAST, music, episodes, or amendments; the model decides from those and cites clauses. | 150 calls, 70 s |
| C: model reads the whole contract | The model gets the full text of every contract covering the title and decides. | 152 calls, 104 s |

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
| Right (three-way) | 100.0% | 92.7% | 89.3% |
| Right, cleared pairs with the key's clause refs | 100.0% | 86.7% | 82.0% |
| Wrongly cleared | 0 | 4 | 5 |
| Cost (USD) | 0.00 | 0.00 (unpriced) | 0.00 (unpriced) |
| Seconds for 150 pairs (8 in parallel) | 1 | 70 | 104 |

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
even when its accuracy fell). Both model methods produced wrongly cleared pairs (4 for search,
5 for whole-contract), the legal risk the statement asks us to report separately, and both were
far slower than rules. Choose B or C instead if the other team's contracts break the
rules (accuracy under 95% on their data) and the model methods measure at least 95% with no
wrongly cleared pair at a cost the run budget ($2.00) allows. This must be confirmed on the
other team's data.

## What failed

- Rules written against our own templates score 100% on our data. That proves little; the
  phrasing stress test shows how far they drop on unfamiliar wording.
- Bedrock and the first Azure key (see the status line). The model methods ran on a different model than the hackathon's, so their accuracy may not carry over.
- Both model methods produced wrongly cleared pairs and cited fewer clauses than the key needs (86.7% and 82.0% right with refs against 92.7% and 89.3% without).

## Open questions

- B and C with the intended models (Claude Sonnet 5.5 or GPT-6.2-Sol) and without rate limits.
- Rules on the other team's contracts, and how many clauses end up `unknown`.
- How many model calls the fallback needs on unfamiliar wording (the cap is 40 calls of 20 clauses).
- Cost per pair of C at full queue size.
