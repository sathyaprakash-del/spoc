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

result = run_usecase(Path("usecase/usecase.yaml"), approve="auto")   # dry run
for step_id, output in result.outputs.items():
    print(step_id, output.model_dump_json(indent=2)[:500])
```

- `make demo` is a dry run: approval steps are shown and recorded as "pending
  approval", nothing is written. To show a real approval, run
  `uv run python -m usecase.run usecase/usecase.yaml --no-dry-run --approve ask`.
- Add your demo's extra packages with `uv add --group demo <package>` so they stay
  out of the main dependencies.
- `demo/` is not linted, type-checked or tested by `make check`.


## The Decision console (statement 7)

The ROIzor Studio front end (`frontend/roizor-studio`) is connected to our real use case through a small
API in `demo/api/server.py`. Two terminals:

```bash
make data SEED=42 OUT=data/out        # once: the data the console opens first
make api                              # backend on http://127.0.0.1:8765  (docs at /docs)
make ui                               # Studio on http://localhost:5173  (needs Node 20.19+)
```

Other datasets (for example the other team's folder) appear in the console's data picker when you start the API
with `SPOC_DATA_DIRS="Label one=path/one;Label two=/path/two" make api`.

What is connected:

- **Studio, Design:** the canvas opens with our chain (the "Launch themed FAST channels" template, from
  `taxonomy.ts` and `studio-mock.ts`). **Test run** runs the real blocks on the data through `POST /api/run` and shows
  each step's real time and what its block did. If the API is down, every step says so.
- **Decision console** (Run & prove, in the left rail, or `/console`): Opportunities (go or no go with revenue against
  cost), Rights (every pair with the clauses behind it), Schedule (the 7 days), Pipeline (the run, step by step),
  Scorecard (the statement's pass test) and Approve (the programming head's approval writes the launch request to
  `outbox/`).
- Everything else in the Studio (Report, Runs history, Manage, Go live, the Assistant) is still the prototype's sample
  behaviour.

The API only reads and runs; the one thing it writes is the outbox, and only from `POST /api/approve`. The scorecard
reads the answer key through `research/eval.py`, as `make eval` does; the system itself never sees it.


## Media Studio backend (the "Opening your Media workspace…" screen)

The Media workspace (business area "Media and Entertainment") needs its own service, `demo/media_api`. Until it
answers, the page stays on "Opening your Media workspace…" or shows "Retry opening workspace".

```bash
make media-api        # terminal 1: the Media service on http://127.0.0.1:8010 (offline; MEDIA_MODEL=1 for the model)
make api              # terminal 2: the Decision console's API (port 8765), optional
make ui               # terminal 3: the Studio on http://localhost:5173, pointed at the Media service
```

Open the Studio at `http://localhost:5173` or `http://127.0.0.1:5173`: the Media service only accepts the demo sign-in
from those two origins. The Studio proxies `/api/media` to the Media service (`SPOC_MEDIA_API`, set by `make ui` from
`MEDIA_PORT`) and `/api` to the console's API (`SPOC_API`).

Port 8000, the service's original default, is often taken by another local project. If something else answers there
(for example "authentication required"), the workspace never opens. That is why `make media-api` defaults to 8010.
