# demo/

Anything that helps you show your use case: a Streamlit or Gradio app, a notebook,
slides, a script that replays a run record, an agent framework (LangChain, CrewAI,
LangGraph, and so on).

Rules:

- **Anything goes here, and only here.** Frameworks and UI libraries may be used in
  `demo/` but never in `blocks/` or `contract/`.
- **Nothing here is plugged into the product.** Only `blocks/` is. If the demo needs
  logic that matters, put it in a block and call the block from the demo.
- Call your use case the same way the runner does, so the demo shows the real thing:

```python
from pathlib import Path
from usecase.run import run_usecase

result = run_usecase(Path("usecase/usecase.yaml"), approve="auto")  # dry run
for step_id, output in result.outputs.items():
    print(step_id, output.model_dump_json(indent=2)[:500])
```

- `make demo` is a dry run: approval steps are shown and recorded as "pending
  approval", nothing is written. To show a real approval, run
  `uv run python -m usecase.run usecase/usecase.yaml --no-dry-run --approve ask`.
- Add your demo's extra packages with `uv add --group demo <package>` so they stay
  out of the main dependencies.
- `demo/` is not linted, type-checked or tested by `make check`.


## Running the Studio (statement 7)

The ROIzor Studio front end (`frontend/roizor-studio`) has two pipelines under "Optimization studio": the
**Archive to FAST channel** (Media API, `demo/media_api`) and the **Trends finder** (`demo/api`). Three terminals:

```bash
make media-api        # the Archive to FAST channel backend, http://127.0.0.1:8010 (the model follows .env; MEDIA_MODEL=0 turns it off)
make api              # the Trends finder backend, http://127.0.0.1:8765  (docs at /docs)
make ui               # the Studio, http://localhost:5173  (needs Node 20.19+)
```

First fill `data/out`: `make regional-data`, `make regional-build`, `make trends`, `make build-out` (see `data/README.md`).

- **Trends finder:** the Studio's Test run is a real run (`demo/api/trends.py`): collect the live trends or reuse the ones
  collected earlier, run the evidence check, build the trend files. When it succeeds it can start the Archive run.
- **Archive to FAST channel:** the first step checks the Trends finder's record (`trend_run.csv`); the run stops there
  if the trends were not checked and built. It is a dry run that waits for the programming head's approval.

## Media Studio backend (the "Opening your Media workspace…" screen)

The Media workspace (business area "Media and Entertainment") needs its own service, `demo/media_api`. Until it
answers, the page stays on "Opening your Media workspace…" or shows "Retry opening workspace".

```bash
make media-api        # terminal 1: the Media service on http://127.0.0.1:8010 (offline; MEDIA_MODEL=1 for the model)
make api              # terminal 2: the Trends finder's API (port 8765)
make ui               # terminal 3: the Studio on http://localhost:5173, pointed at the Media service
```

Open the Studio at `http://localhost:5173` or `http://127.0.0.1:5173`: the Media service only accepts the demo sign-in
from those two origins. The Studio proxies `/api/media` to the Media service (`SPOC_MEDIA_API`, set by `make ui` from
`MEDIA_PORT`) and `/api` to the Trends finder's API (`SPOC_API`).

Port 8000, the service's original default, is often taken by another local project. If something else answers there
(for example "authentication required"), the workspace never opens. That is why `make media-api` defaults to 8010.
