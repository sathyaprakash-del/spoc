# Media Data and Outline parity review

Local continuation completed on 9 December 2026 on `media-plan-audit`. This checkpoint supersedes the earlier multi-selection instructions and unfinished UI parity work. No commit, push, deployment, dataset regeneration or external launch was performed.

## Data

- Uses the shared LibraryPanel table sections and KPI cards, with the same spacing, scrolling and subject breadcrumb as Marketing and Finance.
- The large custom use-case form was removed from Data. Title, goal, owner and definition stay in Outline. Dataset selection, existing-path registration and inventory are a compact Dataset section after the shared tables and KPIs.
- Media source-table actions inspect the actual canonical source stage. They do not create a generic sample browse block. Media's public source tables and actual result fields replace misleading gold-layer identifiers.
- Failed dataset registration preserves the selected dataset. Selection is remembered per saved use case and survives reload.
- The selected subject is a single data domain for browsing. The complete launch template continues to load every required public data dependency.

## Outline

- Uses the shared numbered run-order rows, Spec disclosure, Use case, Scope and grouped definition fields.
- All 16 canonical stages appear in backend execution order and open their actual properties. Extra invalid stages remain visible so they can be repaired.
- Signed-in ownership is read-only; editable title and goal save through the backend and reload with the same values. Programming heads can inspect shared definitions with editing disabled.
- Unsaved definition, layout or graph changes invalidate current validation/test indicators and block run and proposal actions. Manage's secondary run action obeys the same guard. Readiness approval is scoped to the current saved revision and selected run.
- The empty-canvas Compose action now receives its pointer click instead of losing it to the canvas pan handler.
- Output previews skip stages without a stored block output, including the approval gate and added noncanonical nodes.

## Screenshots and visual inspection

The original user screenshots and Marketing/Finance panels were inspected as visual references. Final Media captures cover 1440×900 and 1280×600 in light theme and 390×844 in dark theme. Data registration and inventory and the full Outline Spec are expanded. Every outer scroller and nested overflowing control was captured through its bottom.

- [Screenshot index](../../output/playwright/media-ui-review.html): 33 full-page captures, 6 stitched full-scroll panel images, and reference screenshots.
- [Capture manifest](../../output/playwright/full-scroll-manifest.json): actual scroll positions, content heights, viewports and crop coordinates.
- [Desktop Data, entire scroll](../../output/playwright/media-data-1440x900-light-full-scroll.png).
- [Desktop Outline, entire scroll](../../output/playwright/media-outline-1440x900-light-full-scroll.png).
- [Mobile Data, entire scroll](../../output/playwright/media-data-390x844-dark-full-scroll.png).
- [Mobile Outline, entire scroll](../../output/playwright/media-outline-390x844-dark-full-scroll.png).

Composites are stitched from overlapping screenshots of the real panel, with separate full-page originals retained. Nested tag-control captures remain available in the index. Screenshots and executable tests stay ignored and local; the index is not a deployed site.

## Verification

| Check | Observed result |
| --- | --- |
| Non-generation regression | 188 passed, zero failures/errors/skips; 123.303 seconds. |
| Expanded suite through Playwright MCP | 44 of 45 passed in the expanded attempt; the remaining refresh check passed in a targeted rerun after replacing the harness's unavailable Node timer with Playwright waits. All 45 scenario IDs have passing evidence across these runs. |
| Focused Data/Outline suite through Playwright MCP | 7 of 7 passed: shared content/source navigation, dataset error recovery, every Outline stage, dirty-state guards, save/reload, read-only programming head, dataset persistence. |
| Single selection | All five Media subjects showed exactly one selection and matching details; Home, End and arrow navigation passed. |
| Real backend run of final saved revision | Run `2cb725eb3734805c2c51ea04`, revision 4, completed in 10.737 seconds: 1,500 rights decisions, 9 candidates, 6 GO channels and 528 schedule slots. |
| Approval/export | Expanded tests verified distinct-role review, rejection, concurrency and idempotency. Separately checked all 3 payload checksums for the test's one-channel local package and absence of a rejected proposal package. |
| Original inputs | All 616 supplied dataset file hashes matched the existing baseline. |
| Production build | Passed; Vite retains its bundle-size warning for the main JavaScript chunk. |

Raw evidence: [expanded results and targeted rerun](../../output/playwright/mcp-expanded-results.json), [focused results](../../output/playwright/data-outline-results.json), [regression XML](../../output/playwright/pytest-results.xml).

This continuation used the offline rules/fallback path, with zero model calls and zero provider cost in the recorded final run. It does not repeat or replace the earlier live Kimi evidence. The broader 84-scenario plan, independent human labels, fresh-seed/cross-team checks and submission/research gates are not claimed complete by this UI review.
