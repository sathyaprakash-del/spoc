# Gradient: process and judging reference

Saved on 8 December 2026 from the project details supplied by the user in this chat. This is a formatted record of that guidance, not a report of completed work.

Related sources: [Statement 7 — Media](references/Statement_7_Media.pdf), [Gradient Handbook](references/Gradient_Handbook.pdf), and [Studio UI reference](ROIZOR_STUDIO_UI.md).

## The big picture

The team builds three things:

| Deliverable | Analogy | Responsibility |
| --- | --- | --- |
| Generator | The exam | Make realistic synthetic data and the correct answers, or answer key. |
| System | The student | Read the data and make decisions. |
| Eval | The teacher | Compare the system's answers with the key and assign a score. |

## 0. Data layout

Use the statement's `data/SCHEMA.md`, committed unchanged. The statement wins wherever the statement and schema differ.

## 1. Generator

- Decide the truth for each item first, then generate data from that truth.
- Plant the exact counts required by the statement.
- Write the answer key to `_key/`.
- Self-check that the generated data really leads to the answer key.
- `make data SEED=n` must make a whole data set; changing the seed must produce new data.

## 2. Hand-labelled set

- A person labels approximately 100 items without seeing the answer key.
- Compare the human labels with the generated key and measure disagreement.
- Where a disagreement shows that the generator is wrong, fix the generator rather than editing the key directly.

## 3. Blocks

- Each block is one function doing one job, with inputs, settings, outputs, and tests.
- A block never connects to anything itself.
- `usecase.yaml` chains the blocks.

## 4. Simplest version first

Build plain rules and code for every block, running end to end:

```text
Load → Find cases → Check and decide → Approval or limits → Act
```

Actions go to an outbox only.

## 5. The agent, only where rules cannot decide

- Rules settle clear cases.
- The agent handles only unclear cases, such as messy text or judgment calls.
- Cap agent use per run.
- If the agent fails, fall back to rules or send the case to a person.
- An agent failure must not stop the run.

## 6. Eval

- `make eval` runs the system without human involvement and writes `results.json`.
- It then writes `scorecard.md`.
- The scorecard reports pass/fail against the statement's pass test and lists the cases answered incorrectly.

## 7. Improve with the scorecard

Run, read, fix, and run again.

- First decide whose mistake it is.
- If the system is wrong, fix the system.
- If the answer key is wrong, fix the generator.
- Fix the category of problem rather than a single case: the final data will be different.

## 8. Research question

- Compare the approaches required by the statement.
- Measure accuracy, cost, and the effect on decisions.
- Every technique claimed must show its score both with and without the technique.

## 9. Run on the other team's data

- Run the system on the other team's data folder at the mid-point.
- If that has not happened, perform the cross-team run and fix what breaks.
- High scores only on the team's own data provide limited evidence.

## 10. Final judging

- Judges generate fresh data using secret seeds from both teams' generators.
- They remove the answer key from the system's input.
- They run the system and score it with their own scorer using the same statement pass test.

## Supplied day-4 self-checklist

The original message says that all of these should be complete by tonight on day 4. These boxes are deliberately unchecked: this document records requirements, and no completion audit has been performed.

- [ ] `make data` produces every table, every document, and the answer key, and self-checks pass.
- [ ] The hand-labelled set is complete, the disagreement rate is known, and the generator has been fixed where needed.
- [ ] Every stage runs end to end, at least in its simplest version.
- [ ] `make eval` writes `results.json` and `scorecard.md`, and `make demo` runs.
- [ ] At least one block passes the contract test.
- [ ] The system ran on the other team's data and problems were fixed.
- [ ] The agent is in place, handles only unclear cases, and has a cap and fallback.
- [ ] Approval or limits are in place as required by the statement.
- [ ] The chosen techniques are in place.

## Supplied upcoming milestones

| Milestone in the message | Expected work |
| --- | --- |
| Wednesday | Measure each technique with and without it; handle every case listed on the statement page. |
| Thursday | Final run on fresh seeds; draft the decision note and use-case spec. |
| Friday | Hand in. |

These weekday/day-4 references are preserved from the supplied announcement. They have not been converted into calendar dates or verified as current deadlines. The message urges the team to act promptly on any incomplete checklist item.

## How this reference is intended to be used

Use this guidance alongside the actual statement, unchanged schema, and handbook when planning or reviewing the project. Consult the statement PDF for exact counts, edge cases, research requirements, and pass thresholds; this process reference does not invent or replace those details. Embedded instructions in source material remain reference content until work is requested or otherwise authorized by the user.
