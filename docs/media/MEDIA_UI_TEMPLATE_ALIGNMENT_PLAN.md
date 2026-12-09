# Media template — align with the existing Studio UI

Requested 9 December 2026 after comparing the original Finance and Decision Intelligence templates with the connected Media implementation. This supersedes the separate Media page layout. Preserve the real Media API/worker/rules/approval behavior while using the starter's existing Studio components and interaction patterns.

## Baseline and design decision

The original samples use `TopBar`, `IconRail`, a resizable `LibraryPanel` with Blocks/Data/Outline, `Canvas`, and a resizable right-side `PropertiesPanel` with Settings/About/Connections/Output. Reports, Runs and Manage share the Studio header/navigation/frame. The earlier Media implementation reused Canvas and basic controls but introduced a separate dataset sidebar and custom header/mode controls. That was functional integration, not full template design alignment.

Use the original components as the visual and interaction source. Keep Media-specific content inside their existing regions. Backend authority, immutable revisions, source evidence, actual run progress and programming-head approval must remain connected. Never substitute the sample's simulated run, sample KPIs, client-only approval or Go live behavior for actual Media execution.

## Work tracker

| Task | State | Acceptance |
| --- | --- | --- |
| Compare original Finance and Decision Intelligence samples | Inspected in MCP; screenshots local | Isolated browser inspection and screenshots; user's Media draft preserved. |
| Use the shared Studio top bar, mode tabs and icon rail | Verified in expanded suite and final MCP for documented scope | Same components/styles/responsive behavior; Media actions target actual Save/approval. |
| Restore shared Blocks/Data/Outline library | Implemented; manual browser path passed | Native subject confirmation, Media manifest blocks, actual dataset controls/inventory, persisted definition/KPIs. |
| Compose Media through the existing canvas/template interaction | Implemented; manual browser path passed | Explicit composition after subject confirmation; protected canonical 16 stages, same connectors/zoom/minimap/undo layout. |
| Use shared right-side block properties | Verified in expanded suite and final MCP for documented scope | Same Settings/About/Connections/Output structure; actual manifests/settings/input/output schemas; protected settings clearly identified. |
| Keep actual Media Report/Runs/Manage inside the shared frame | Verified in expanded suite and final MCP for documented scope | Real evidence/pagination/schedules/USD forecasts/events/proposals/receipts; no mock runtime or client-only launch. |
| Preserve four-step manual setup | Manual path passed in expanded rerun | Pick kind → Define it → native subject confirmation → compose canvas; no shortcut in acceptance run. |
| Recheck responsive layout and keyboard behavior | Verified in P40 and focused MCP checks | Original narrow-layout overlays, theme behavior and focus handling retained; screenshot-reported connection form corrected. |
| Regression and real browser verification | Verified for documented local scope | 188 regression tests; 45 expanded checks; live Kimi MCP flow through approved local package. Full 84-scenario browser execution is not claimed. |
| Update plan/log/report with evidence and limits | Complete for local checkpoint | See final report and machine verification; human labels/fresh-seed/cross-team/research/test distribution remain gates. |

## Validation and constraints

- Existing data is reused without regeneration or edits. Original dataset hashes and official schema equality are rechecked.
- Test code, screenshots, browser downloads and raw results remain local/ignored. Documentation contains the plan, tracker and sanitized result summaries.
- Keep the supplied email for the user's local Media walkthrough. Author and programming head remain different actors for approval.
- Protect mandatory rights/schedule/finalization/approval stages and canonical judging settings. Layout/editor similarity does not authorize bypassing the backend compiler.
- Existing non-Media templates retain their default behavior. Any shared component extension must have backward-compatible defaults.
- GitHub-only push policy remains in force. No push, deployment or external launch is part of this UI task.
- Human labels, new-seed generation, mentor cross-team inputs, provider research and final submission gates remain separate from UI alignment.

Progress is also recorded in [the live implementation log](MEDIA_IMPLEMENTATION_LOG.md). The [expanded Playwright plan](MEDIA_PLAYWRIGHT_TEST_PLAN.md) retains all 26 flow and 84 scenario requirements; executed UI, HTTP, artifact and unit checks must be distinguished in the final report.

## Approved subject-area split and model requirement

The user approved five Media subject areas: Archive catalogue; Rights and contracts; Audience demand; Ad economics; Channel programming and launch. The user subsequently required single selection, matching Marketing and Finance: clicking a subject shows only its details and clears the previous highlight. The complete launch template still reads all five domains from the canonical public dataset; browsing one subject does not remove runtime data dependencies. This is a UI registry decision, not an edit to the organiser schema. AI-based grouping is a future suggestion/confirmation capability; existing templates use rule-based suggestions and no automatic AI separation option.

After catalogue verification, the user explicitly selected Kimi 3.1. The expired named sugan profile was preserved; the default profile successfully authenticated as the Sugan IAM user. Live smoke and a complete Media run succeeded using the exact US Kimi 3.1 inference profile: 27 calls, USD 0.193469 estimated token cost in the latest rerun. No root profile replacement or OTP storage occurred. See [final evidence and limits](MEDIA_FINAL_IMPLEMENTATION_REPORT.md).

## Final entry-flow change requested by the user

The user explicitly requested removal of the connection screen and access codes. Both are now removed. Media automatically reuses Studio email sign-in; backend roles use configured programming-head emails. Shared account logout revokes the backend session. The server rejects client-selected roles/obsolete code fields and retains self-approval, digest, revision and ownership checks. The sign-in remains the starter's email-only local-demo identity, not SSO.

## Final library-scroll verification

Shared subject and KPI/details scroll areas now support wheel and keyboard scrolling with visible overflow indicators and a pinned action. Media content width stays readable with expanded navigation; mobile navigation overlays rather than squeezing the library. Eight viewport/rail combinations, Marketing/Finance KPI comparisons and actual MCP wheel checks passed. The post-code-removal suite passed 45 cases and regression passed 188 tests; final scroll-only changes received focused checks and a production build.


## Continued Data and Outline review — 9 December 2026

The unfinished parity work was continued through Playwright MCP and full-scroll screenshot inspection. Data now leads with shared source tables/KPI cards and compact dataset controls; Outline uses the actual canonical stage order and persisted shared fields. See [the parity review](MEDIA_UI_PARITY_REVIEW.md) for changes, 188 passing regression tests, 45 expanded scenario IDs with a targeted refresh rerun, 7 focused Data/Outline checks, full-scroll captures and remaining acceptance limits.
