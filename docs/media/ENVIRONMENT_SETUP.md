# Local project environment

**Current local checkpoint, 9 December 2026:** See the [final implementation report](MEDIA_FINAL_IMPLEMENTATION_REPORT.md) and [machine verification](audit/MEDIA_FINAL_VERIFICATION.json) for shared-template alignment, the connection-form fix, live Kimi 3.1 run and current verification. Earlier counts/planning text below are historical where superseded. The separate connection gate and access-code mechanism have now been removed; Media reuses the Studio email with server-configured local roles.

Created 8 December 2026 at repository root as `.venv` on branch `media-plan-audit`.

## Installed environment

- CPython 3.13.15, satisfying the project's Python 3.11+ requirement.
- `uv sync --all-extras --frozen` completed successfully, initially installing 41 locked packages including core dependencies, development checks, and the declared optional provider adapters.
- `include-system-site-packages = false`; the environment reports `sys.prefix != sys.base_prefix`.
- Core packages include DuckDB, NetworkX, Pydantic and PyYAML. Development tools include pytest, mypy and Ruff. Declared adapters include Anthropic, OpenAI and Bedrock/Boto3 dependencies.
- The existing Media use case completed an explicit `model=None`, unattended dry run inside this environment. It made zero model calls and planned local outbox files without writing them. The [offline scorecard](audit/MEDIA_OFFLINE_BASELINE_SCORECARD.md) records the dataset-specific result.

The subsequent Media implementation added and locked FastAPI/Uvicorn and their dependencies: 46 installed distributions were present after sync. The API now runs from this same root environment; see [current implementation commands](MEDIA_IMPLEMENTATION.md). Browser-only Playwright/formatting tools were installed under ignored `.local-tests/media/node_modules`; they are not global installs.

## Frontend dependencies

The frontend retains its Node/npm dependency directory at `frontend/roizor-studio/node_modules`. A Python virtual environment does not isolate Node packages or require downloading them again. Both tools can run from a terminal where the Python environment is active.

```powershell
# From repository root:
.\.venv\Scripts\Activate.ps1

# Or call the environment directly without activation:
.\.venv\Scripts\python.exe -m usecase.run usecase/usecase.yaml --dry-run

# Frontend, in another terminal or after changing directories:
cd frontend/roizor-studio
npm run dev
```

Direct runner commands do not automatically load `.env`; the example above is a dry-run/offline command unless model settings already exist in the shell. Use the repository's documented `uv --env-file`/Make workflow for an explicitly authorized provider run. No real model invocation was needed for this setup or data audit.

## Ignore rules

The existing root `.venv/` rule is retained. Added root rules ignore `.playwright-cli/` browser automation output and `tmp/` audit scratch files. `.local-tests/` and the six new block-test paths are also ignored to honor the user's local-only test instruction; test distribution is an explicit publication limitation. The frontend's local ignore rules cover `node_modules/`, `dist/`, `.npm-cache/`, and TypeScript build-info files. Reports under `docs/` remain visible to Git.

## Verification limitation

The final optional `uv pip check` attempt outside the sandbox was not executed: automatic approval review could not complete because the account reached its usage limit. This was a review-service failure, not a finding that the command was unsafe. The installation command succeeded, the isolation checks succeeded, and the actual offline Media run succeeded; no successful dependency-consistency result is claimed for that blocked optional command.
