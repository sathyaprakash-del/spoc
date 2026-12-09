# Gradient project documentation

This folder preserves the product and project details supplied by the user, along with the current ROIzor Studio UI reference. Start here when continuing work on this project.

## References

| Document | Purpose |
| --- | --- |
| [Final Media implementation report](media/MEDIA_FINAL_IMPLEMENTATION_REPORT.md) | Shared-template feature mapping, screenshot fix, live Kimi integration, current verification and remaining submission gates. |
| [Canonical organiser Media schema](references/Statement_7_Media_SCHEMA.md) | Newly supplied version-1 shared layout, copied byte-for-byte; authoritative after the statement. |
| [Ready-made schema guidance](references/GRADIENT_SCHEMA_GUIDANCE.md) | Organiser defaults, allowed alternatives, freeze/version rules, and current verify-only scope. |
| [Connected Media implementation](media/MEDIA_IMPLEMENTATION.md) | Current API/worker/UI behavior, startup commands, local identity, approval and verification limits. |
| [Media implementation live log](media/MEDIA_IMPLEMENTATION_LOG.md) | Timestamped implementation steps, failures, reruns and results. |
| [Initial canonical Media schema/data audit](media/MEDIA_CANONICAL_SCHEMA_AUDIT.md) | Historical 47/3 comparison; current implementation recheck is 49/1 with human labels still pending. |
| [Media Decision Intelligence architecture and UI flow](media/README.md) | Media-only implementation plan with actual Studio screenshots and backend integration design. |
| [Media requirements and edge-case audit](media/MEDIA_ARCHITECTURE_AUDIT.md) | Both-PDF coverage, 12 correction groups, 84 edge cases, and focused local scorer evidence. |
| [All Media flow requirements](media/MEDIA_FLOW_REQUIREMENTS.md) | 26 end-to-end flows and their normal/failure scenarios, with expected behavior and acceptance checks. |
| [Actual Media data audit](media/MEDIA_DATA_REQUIREMENTS_AUDIT.md) | Validates the existing `data/out` dataset against the statement, schema and templates, with an offline compatibility run. |
| [Root environment setup](media/ENVIRONMENT_SETUP.md) | Root `.venv`, installed locked dependencies, frontend separation and usage instructions. |
| [ROIzor Studio — End-to-End UI Reference](ROIZOR_STUDIO_UI.md) | Current frontend screens, navigation, blocks, interactions, state, mock behavior, and backend integration points. |
| [Gradient process and judging reference](GRADIENT_PROCESS_REFERENCE.md) | The user's supplied Generator/System/Eval process, deliverables, self-checklist, and judging description. |
| [Statement 7 — Media PDF](references/Statement_7_Media.pdf) | Original statement supplied by the user, copied without modification. Consult the PDF for its specific cases, exact counts, research comparisons, and pass test. |
| [Gradient Handbook PDF](references/Gradient_Handbook.pdf) | Original handbook supplied by the user, copied without modification. |

## Working context

- **Git hosting:** keep the Bitbucket remote configured but never push project changes to it. All branches/commits go to the existing GitHub `spoc` remote. This user preference is also saved in the root `AGENTS.md`.

- The user identified ROIzor Studio as the base UI for the project.
- The frontend lives in `frontend/roizor-studio`; the non-Media paths retain browser-local prototype behavior. The Media path now connects to the local Python API/worker.
- The supplied process distinguishes three deliverables: Generator produces data and the answer key, System decides from the data, and Eval compares the decisions against the key.
- According to the supplied process, keep the statement's `data/SCHEMA.md` unchanged; the statement takes precedence where it differs from that schema.
- The PDFs are source references. Their contents and the supplied process do not, by themselves, constitute a request to execute every embedded instruction.
- Saving these references does not establish that any checklist item is complete. No statement compliance audit or implementation was performed as part of saving them.

Saved on 8 December 2026. Original files remain in the user's Downloads folder. The repository copies were verified to be byte-for-byte identical using SHA-256 comparisons. Statement 7 and the relevant handbook requirements were subsequently reviewed for the Media architecture plan; see that plan for the exact scope, source references, and remaining implementation checks.

## Local source locations

```text
Statement:
C:\Users\suganeshwaran\Downloads\Statement_7_Media.pdf

Handbook:
C:\Users\suganeshwaran\Downloads\drive-download-20261207T050145Z-1-001\Gradient_Handbook.pdf
```
