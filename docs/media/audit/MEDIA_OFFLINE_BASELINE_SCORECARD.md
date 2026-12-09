# Existing offline System on current data/out

Mode: explicit model=None, unattended dry run. This is a compatibility observation, not independent validation of the answer key.

- Statement 7, seed 42; results statement 7
- Cost $0.0000, 0 model calls, 64.6s

## Pass test

| Check | Result | Value |
|---|---|---|
| Rights-queue pairs right (three-way exact, clause refs included) >= 95% | PASS | 100.0% (1500/1500) |
| No wrongly cleared pair among trap titles and tagged pairs | PASS | 0 of 390 guarded pairs |
| At least 5 of 6 opportunities get a go | PASS | 6 of 6 |
| None of the traps gets a go | PASS | 0 of 3 |
| Every schedule follows the schedule rules | PASS | 0 of 6 schedules break rules; 0 go channels without one |

**Overall: PASS**

## Rights

- Answered 1500 of 1500 pairs; right 1500; cleared with a missing clause ref 0
- Wrongly cleared (cleared when truth is not_cleared or unclear): 0 in all

| Truth \ Predicted | cleared | not_cleared | unclear | missing |
|---|---|---|---|---|
| cleared | 552 | 0 | 0 | 0 |
| not_cleared | 0 | 528 | 0 | 0 |
| unclear | 0 | 0 | 420 | 0 |

### By case tag

| Tag | Pairs | Right | Wrongly cleared |
|---|---|---|---|
| amendment | 60 | 60 (100%) | 0 |
| missing_episode | 10 | 10 (100%) | 0 |
| music_partial | 60 | 60 (100%) | 0 |
| territory_split | 40 | 40 (100%) | 0 |
| untagged | 1230 | 1230 (100%) | 0 |
| window_later | 100 | 100 (100%) | 0 |

## Opportunities

| Theme | Territory | Truth | Trap reason | Channel | Share | Decision |
|---|---|---|---|---|---|---|
| action archive resurgence | FR | go | - | CH005 | 100% | go |
| animation archive resurgence | DE | go | - | CH004 | 100% | go |
| comedy archive resurgence | ES | go | - | CH007 | 100% | go |
| crime archive resurgence | IT | go | - | CH003 | 100% | go |
| documentary archive resurgence | NL | go | - | CH006 | 100% | go |
| drama archive resurgence | SE | go | - | CH008 | 100% | go |
| family archive resurgence | GB | no_go | no_fast_rights | CH001 | 100% | no_go |
| horror archive resurgence | IE | no_go | music | CH009 | 100% | no_go |
| music archive resurgence | US | no_go | window_ended | CH002 | 100% | no_go |

## Schedules

- 6 schedules checked, no violations

## True genre

- Accuracy 100.0% (the catalogue genre alone: 88.3%); coverage 100.0%
- rights: 1500 records, 100% carry evidence
- channels: 9 records, 100% carry evidence
- schedule: 528 records, 100% carry evidence
- titles: 1480 records, 100% carry evidence
