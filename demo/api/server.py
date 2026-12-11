"""The Trends finder's backend: a small HTTP API for the Studio.

    make api                          # http://127.0.0.1:8765  (docs at /docs)

It serves what the Trends finder pipeline shows and runs (demo/api/trends.py): the real run and its history, the
setup it reads from the config files, and the report made from the files the run wrote. The Archive to FAST channel
pipeline has its own backend (demo/media_api, `make media-api`).
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from demo.api.trends import router as trends_router

app = FastAPI(title="SPOC Trends finder", version="2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(trends_router)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True}
