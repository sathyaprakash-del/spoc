# make help    lists the targets. Every target runs inside the repo's .venv via uv.
# Settings in .env (copy .env.example) are passed to every target.
-include .env
export

SEED ?= 42
OUT ?= data/out
DATA_DIR ?= data/out
SAMPLE := examples/sample_reviews
SAMPLE_DATA_DIR ?= $(SAMPLE)/data/out

.PHONY: help setup check format data eval demo compare-rights ablations sweep api media-api ui db scout trends build-out regional-build regional-data labelsheet labelcheck sample-data sample-eval sample-demo clean

help:
	@echo "make setup         create .venv and install everything (uv)"
	@echo "make check         format check, lint, types, tests (run before you push)"
	@echo "make format        apply ruff formatting and safe lint fixes"
	@echo "make data SEED=42 OUT=data/out   run data/generate.py (key goes to OUT/_key/)"
	@echo "make eval DATA_DIR=data/out      unattended run -> research/results.json + scorecard.md"
	@echo "make demo DATA_DIR=data/out      run usecase/usecase.yaml as a dry run"
	@echo "make compare-rights DATA_DIR=data/out N=150   rules vs search vs whole-contract rights check"
	@echo "make ablations DATA_DIR=data/out    each technique with and without it"
	@echo "make sweep SEEDS=\"101 102\" EXTRA=dir   fresh-seed run with the pass test (judges' rehearsal)"
	@echo "make db DATA_DIR=data/out WEEKS=23   load the dataset into data/out/live/spoc.duckdb (weekly tables: latest WEEKS weeks)"
	@echo "make scout WEEKS=23                 collect India trend signals (Wikipedia page views) into data/out/live/spoc.duckdb"
	@echo "make trends                       last 10 days of Tamil and Telugu trends -> data/out/live/*.csv"
	@echo "make regional-data                invented Indian films, dramas and their rights as CSV lists -> data/out/regional/"
	@echo "make regional-build               turn those lists into the archive files in data/out (then run make build-out)"
	@echo "make build-out                    rewrite the trend files in data/out from data/out/live (archive untouched)"
	@echo "make api                           backend for the Studio front end (http://127.0.0.1:8765/docs)"
	@echo "make media-api                     the Media Studio's backend (port MEDIA_PORT, default 8010); run it with make ui"
	@echo "make ui                            ROIzor Studio + Decision console (http://localhost:5173; needs Node 20.19+, run make api too)"
	@echo "make labelsheet DATA_DIR=data/out N=100   blind sheet of pairs to label by hand"
	@echo "make labelcheck DATA_DIR=data/out         disagreement rate of the hand labels vs the key"
	@echo "make sample-data | sample-eval | sample-demo   the same for the worked sample"

WEEKS ?= 23

setup:
	uv sync --all-extras

# Tests never call a real model: MODEL_PROVIDER is cleared for pytest.
db:
	uv run python data/build_db.py --data-dir $(DATA_DIR) --out data/out/live/spoc.duckdb --weeks $(WEEKS)

scout:
	uv run python -m scout.run --db data/out/live/spoc.duckdb --weeks $(WEEKS)

trends:
	uv run python -m scout.trends --languages ta te --days 10 --out data/out/live

regional-data:
	uv run python data/regional.py --seed $(SEED) --out data/out/regional

build-out:
	uv run python -m scout.build_out --dir data/out

regional-build:
	uv run python data/regional_canon.py --lists data/out/regional --out data/out --seed $(SEED)

check:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	MODEL_PROVIDER= uv run pytest

format:
	uv run ruff format .
	uv run ruff check --fix .

data:
	uv run python data/generate.py --seed $(SEED) --out $(OUT)

eval:
	uv run python -m research.eval --data-dir $(DATA_DIR)

demo:
	uv run python -m usecase.run usecase/usecase.yaml --dry-run --data-dir $(DATA_DIR)

N ?= 100

compare-rights:
	uv run python -m research.compare_rights --data-dir $(DATA_DIR) --n $(N)

ablations:
	uv run python -m research.ablations --data-dir $(DATA_DIR)

SEEDS ?= 101 102 103 104 105
sweep:
	uv run python -m research.seed_sweep --seeds $(SEEDS) $(if $(EXTRA),--extra $(EXTRA),)

api:
	uv run --group demo uvicorn demo.api.server:app --host 127.0.0.1 --port 8765

# The Media Studio's backend (the macOS/Linux version of scripts/start-media-api.ps1). Offline unless MEDIA_MODEL=1.
MEDIA_PORT ?= 8010
media-api:
	set -a; . config/media-local.env.example; set +a; \
	MEDIA_ENABLE_MODEL=$(if $(filter 1,$(MEDIA_MODEL)),1,0) \
	uv run --group demo uvicorn demo.media_api.app:app --host 127.0.0.1 --port $(MEDIA_PORT)

ui:
	cd frontend/roizor-studio && npm install && SPOC_MEDIA_API=http://127.0.0.1:$(MEDIA_PORT) npm run dev

labelsheet:
	uv run python -m research.testset.label_sheet --data-dir $(DATA_DIR) --n $(N)

labelcheck:
	uv run python -m research.testset.compare_labels --data-dir $(DATA_DIR)

sample-data:
	uv run python $(SAMPLE)/data/generate.py --seed $(SEED) --out $(SAMPLE_DATA_DIR)

sample-eval:
	uv run python -m examples.sample_reviews.research.eval --data-dir $(SAMPLE_DATA_DIR)

sample-demo:
	uv run python -m usecase.run $(SAMPLE)/usecase.yaml --dry-run --data-dir $(SAMPLE_DATA_DIR)

clean:
	rm -rf runs outbox $(SAMPLE)/outbox .mypy_cache .ruff_cache .pytest_cache
