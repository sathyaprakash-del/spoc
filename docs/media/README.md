# Media Decision Intelligence implementation design

Only the Media FAST-channel launch decision is in scope.

**Current verification:** [canonical schema/data audit](MEDIA_CANONICAL_SCHEMA_AUDIT.md) — supplied official schema saved unchanged; 50 checks, 47 pass and 3 open repository/research/System-output failures. This supersedes older schema assumptions. See the [implementation status and change checklist](MEDIA_BACKEND_ARCHITECTURE.md#current-document-readiness-and-implementation-status) before coding.

1. [End-to-end backend architecture plan](MEDIA_BACKEND_ARCHITECTURE.md): requirements, current implementation inventory, runtime/approval/data boundaries, block flow, APIs, persistence, evaluation, and delivery phases.
2. [UI flow with 10 actual screenshots](MEDIA_UI_FLOW.md): current Decision Intelligence controls and the proposed Media mapping.
3. [Media statement](../references/Statement_7_Media.pdf) and [handbook](../references/Gradient_Handbook.pdf): original requirements.
4. [Requirements and edge-case audit](MEDIA_ARCHITECTURE_AUDIT.md): full PDF coverage, plan corrections, local scorer probes, and implementation acceptance cases.
5. [All Media flow requirements](MEDIA_FLOW_REQUIREMENTS.md): 26 flows with inputs, normal/failure outcomes, UI/API behavior, and acceptance evidence.
6. [Actual data requirements audit](MEDIA_DATA_REQUIREMENTS_AUDIT.md): current `data/out` structure, full-row checks, template/schema drift, key consistency, and quality limitations.
7. [Root environment setup](ENVIRONMENT_SETUP.md): isolated Python packages, frontend dependency location, activation, and verification results.

Screenshots are current-prototype evidence, not a claim that Media has already been integrated. The Media Architecture browser context used Marketing temporarily because a Media business area does not yet exist. The proposed implementation must add a real Media taxonomy and data mapping.
