# make help    lists the targets. Every target runs inside the repo's .venv via uv.
# Settings in .env (copy .env.example) are passed to every target.
-include .env
export

SEED ?= 42
# The Media Studio uses the model set in .env (the one the Trends finder uses) unless MEDIA_MODEL=0; no MODEL_PROVIDER means offline
MEDIA_MODEL ?= $(if $(MODEL_PROVIDER),1,0)
DATA_DIR ?= data/out
SAMPLE := examples/sample_reviews
SAMPLE_DATA_DIR ?= $(SAMPLE)/data/out

.PHONY: help setup check format eval demo api media-api ui trends build-out regional-data regional-build sample-data sample-eval sample-demo clean

help:
	@echo "make setup         create .venv and install everything (uv)"
	@echo "make check         format check, lint, types, tests (run before you push)"
	@echo "make format        apply ruff formatting and safe lint fixes"
	@echo ""
	@echo "The data (all of it in data/out):"
	@echo "  make regional-data    invented Indian films, dramas and their rights as CSV lists -> data/out/constant/regional/"
	@echo "  make regional-build   turn those lists into the archive files in data/out/constant/"
	@echo "  make trends           last 10 days of Tamil and Telugu trends -> data/out/live/*.csv"
	@echo "  make build-out        check the trends, then write the trend files in data/out from data/out/live"
	@echo ""
	@echo "make eval DATA_DIR=data/out   unattended run -> research/results.json + scorecard.md"
	@echo "make demo DATA_DIR=data/out   run usecase/usecase.yaml as a dry run"
	@echo "make api           the Trends finder's backend (http://127.0.0.1:8765/docs)"
	@echo "make media-api     the Archive to FAST channel backend (port MEDIA_PORT, default 8010)"
	@echo "make ui            ROIzor Studio (http://localhost:5173; needs Node 20.19+, run make api and make media-api too)"
	@echo "make sample-data | sample-eval | sample-demo   the same for the worked sample"

setup:
	uv sync --all-extras

trends:
	uv run python -m scout.trends --languages ta te --days 10 --out data/out/live

regional-data:
	uv run python data/regional.py --seed $(SEED) --out data/out/constant/regional

regional-build:
	uv run python data/regional_canon.py --lists data/out/constant/regional --out data/out --seed $(SEED)

build-out:
	uv run python -m scout.build_out --dir data/out --check

# Tests never call a real model: MODEL_PROVIDER is cleared for pytest.
check:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	MODEL_PROVIDER= uv run pytest

format:
	uv run ruff format .
	uv run ruff check --fix .

eval:
	uv run python -m research.eval --data-dir $(DATA_DIR)

demo:
	uv run python -m usecase.run usecase/usecase.yaml --dry-run --data-dir $(DATA_DIR)

api:
	uv run --group demo uvicorn demo.api.server:app --host 127.0.0.1 --port 8765

# The Archive to FAST channel's backend (the macOS/Linux version of scripts/start-media-api.ps1).
MEDIA_PORT ?= 8010
media-api:
	set -a; . config/media-local.env.example; set +a; \
	MEDIA_ENABLE_MODEL=$(if $(filter 1,$(MEDIA_MODEL)),1,0) \
	uv run --group demo uvicorn demo.media_api.app:app --host 127.0.0.1 --port $(MEDIA_PORT)

ui:
	cd frontend/roizor-studio && npm install && SPOC_MEDIA_API=http://127.0.0.1:$(MEDIA_PORT) npm run dev

sample-data:
	uv run python $(SAMPLE)/data/generate.py --seed $(SEED) --out $(SAMPLE_DATA_DIR)

sample-eval:
	uv run python -m examples.sample_reviews.research.eval --data-dir $(SAMPLE_DATA_DIR)

sample-demo:
	uv run python -m usecase.run $(SAMPLE)/usecase.yaml --dry-run --data-dir $(SAMPLE_DATA_DIR)

clean:
	rm -rf runs outbox $(SAMPLE)/outbox .mypy_cache .ruff_cache .pytest_cache
