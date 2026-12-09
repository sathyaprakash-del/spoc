# Local Playwright MCP verification of the Azure VM app

Tested9December2026 with the local Playwright MCP browser at **http://20.127.102.236/**, not a local-dev substitute. PostgreSQL was already active. An actual pre-migration browser cookie survived the cutover and VM reboot; session/datasets/specs/runs/proposals returned200. Real UI sign-in/logout was also tested for the new run author and programming head. No production decisions were changed by the UI inspection.

## Screens and data comparisons

- Design loaded the saved Media canvas and registered public dataset. An unrun selected draft correctly showed the empty Report state. Selecting the completed hosting flow restored its old report/history/proposals.
- New PG+GPT run7a7becb857599c064621b166: API summary and UI showed1,500rights pairs,552cleared/528not-cleared/420unclear,9candidates/6GO,528total schedule slots. API recorded25modelcalls,$0.056986,105.06s. Runs UI showed25calls and rounded$0.0570, matching its display precision.
- Nine channel rows had the correct theme/territory/uplift/slot-hours/revenue/cost/margin/decision columns. Example CH001:3.5745x,10.283hours,$1,351.00revenue,$95.50cost,$1,255.50margin,NO_GO. Economics detail uses USD. Aggregate GO revenue$91,406.36/cost$2,223.14 matches API summary.
- Dashboard observed KPIs were21.95search interest,84.93%fill,$20.85CPM, derived from actual /dashboard week values and formatting. Previous-period values were21.56,86.33%,$20.98. These are sample public-data outputs, not business forecasts independently certified.
- Rights showed25rows/page with1500total; Next pairs moved T0001...T0025 to T0026...T0050. Title/territory/rights/reason/evidence columns matched the corresponding authenticated records endpoint. It is pagination, not missing1,475rows.
- Schedule default CH001 was NO_GO with0exported slots. Selecting GO channelCH003 loaded25rows of its channel-filtered schedule; first T0181,2026-12-15T00:00–01:52, matched API. The528figure is all-channel total, not this page size.
- Public evidence dialog opened C0003 section1.1 and contracts/C0003.md, with the FAST/FR/licence-window/title-schedule text. No evaluator source was exposed.
- Manage showed old rejected proposal plus published receipt57d3569805e30a569d479657,6GOchannels/13files/outbox path. Programming-head UI/session role was programming_head; author-owned save was disabled. No new approval or emission was performed. Automated isolated API tests separately proved distinct approval/idempotence/rejection guards.
- Refresh retained the selected completed flow and data. Final approver navigation reported **0console errors/0warnings**, with no alert banner. Real Media catalog/spec/dataset/run/records/evidence/dashboard/proposal requests returned200.

## Honest limits and probe errors

The legacy Decision console /console calls an excluded evaluator-era API and visibly returns404. It remains out of serving scope; exposing evaluator material was not an acceptable workaround. A selected saved Media deep link can require one refresh when switching an already-open workspace; after refresh the correct stored flow/report loaded. API-created sample specs without full UI setup can show Unsaved defaults; the inspection did not save over them.

Three exploratory comparison requests initially used incorrect endpoint suffixes without /records and returned404. They were test-probe errors, corrected to the observed application /records/channels, /records/schedule and /records/rights routes; the actual UI requests returned200 and comparisons passed. These were not migration failures. No artificial outage/error injection or full accessibility certification was performed.

Screenshots are local-only under ignored output/playwright/postgresql/: postgres-old-report.png(empty state),postgres-migrated-old-report.png,postgres-new-report.png,postgres-approver-manage.png. No screenshots or raw session/network credentials are published to Git.

Native-local addendum: localhost5173 UI/health loaded against the native clone; authenticated cloned-history summary/evidence were separately read through API18001. Detailed screens above refer to the VM-IP test. No additional paid model run was needed.

