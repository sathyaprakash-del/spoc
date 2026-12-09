# Media Decision Intelligence implementation design

Only the Media FAST-channel launch decision is in scope.

Start with the [final local implementation report](MEDIA_FINAL_IMPLEMENTATION_REPORT.md) for current template alignment, the connection-form fix, live Kimi 3.1 run, 188 regression tests, 45 expanded checks and submission limits. Earlier checkpoints below are retained as historical evidence.

**Current local implementation:** [connected Media guide](MEDIA_IMPLEMENTATION.md), [live progress log](MEDIA_IMPLEMENTATION_LOG.md) and [verification record](audit/MEDIA_IMPLEMENTATION_VERIFICATION.json). The Media API/worker/UI and approval-bound local package now work together. The [current canonical recheck](audit/MEDIA_IMPLEMENTATION_CANONICAL_RESULTS.json) is 49/50 passing; the remaining failure is missing human labels. Original input data is unchanged. Implementation is local/uncommitted; fresh-seed, cross-team and research evidence remain open.

1. [End-to-end backend architecture plan](MEDIA_BACKEND_ARCHITECTURE.md): requirements, current implementation inventory, runtime/approval/data boundaries, block flow, APIs, persistence, evaluation, and delivery phases.
2. [UI flow with 10 actual screenshots](MEDIA_UI_FLOW.md): current Decision Intelligence controls and the proposed Media mapping.
3. [Media statement](../references/Statement_7_Media.pdf) and [handbook](../references/Gradient_Handbook.pdf): original requirements.
4. [Requirements and edge-case audit](MEDIA_ARCHITECTURE_AUDIT.md): full PDF coverage, plan corrections, local scorer probes, and implementation acceptance cases.
5. [All Media flow requirements](MEDIA_FLOW_REQUIREMENTS.md): 26 flows with inputs, normal/failure outcomes, UI/API behavior, and acceptance evidence.
6. [Actual data requirements audit](MEDIA_DATA_REQUIREMENTS_AUDIT.md): current `data/out` structure, full-row checks, template/schema drift, key consistency, and quality limitations.
7. [Root environment setup](ENVIRONMENT_SETUP.md): isolated Python packages, frontend dependency location, activation, and verification results.

The ten published screenshots are historical prototype evidence. Marketing was used temporarily during planning; the implemented Media path now has its own taxonomy and data mapping. New browser test screenshots remain local/ignored by request.
