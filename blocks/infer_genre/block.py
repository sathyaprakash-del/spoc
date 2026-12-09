"""infer_genre: find each title's real genre from its synopsis.

The catalogue genre is sometimes wrong. A naive Bayes model learns which words go with
which genre from the catalogue itself (most labels are right), is refined once on its own
predictions, and then overrules the catalogue only when it is confident. No word list is
hard-coded, so it works on any team's archive. Optionally a model reads the titles the
classifier is unsure about (capped per run).
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Literal

from pydantic import BaseModel, Field

from contract.block import Block, BlockContext, BlockResult
from contract.model import ModelError
from contract.scoring import Evidence

STOP = {
    "a", "an", "the", "and", "of", "in", "to", "is", "are", "was", "with", "for", "on", "at", "by", "as", "or",
    "where", "when", "that", "this", "it", "its", "his", "her", "their", "no", "one", "must", "before", "out",
    "from", "over", "into", "who", "has", "have", "had", "be", "but", "all", "week", "soon", "then", "leave",
}  # fmt: skip


class InferGenreInput(BaseModel):
    """No inputs: titles are read from the store."""


class GenreResult(BaseModel):
    """One record of type "titles" in results.json."""

    title_id: str
    true_genre: str
    method: Literal["catalogue", "classifier", "model"]
    evidence: list[Evidence]


class InferGenreOutput(BaseModel):
    results: list[GenreResult]
    titles_total: int
    changed: int
    model_read: int
    summary: str


class InferGenreSettings(BaseModel):
    method: Literal["classifier", "catalogue"] = "classifier"
    min_confidence: float = Field(default=0.8, ge=0.5, le=1.0)
    use_model: bool = False
    max_model_calls: int = Field(default=10, ge=0)
    batch_size: int = Field(default=20, ge=1, le=100)


class _Pick(BaseModel):
    title_id: str
    genre: str


class _Picks(BaseModel):
    picks: list[_Pick]


def tokens(text: str) -> list[str]:
    return [
        w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP and len(w) > 2
    ]


class NaiveBayes:
    def __init__(self, alpha: float = 0.5) -> None:
        self.alpha = alpha
        self.word_counts: dict[str, Counter[str]] = defaultdict(Counter)
        self.class_counts: Counter[str] = Counter()
        self.vocab: set[str] = set()

    def fit(self, docs: list[list[str]], labels: list[str]) -> None:
        self.word_counts = defaultdict(Counter)
        self.class_counts = Counter()
        self.vocab = set()
        for words, label in zip(docs, labels, strict=True):
            self.class_counts[label] += 1
            self.word_counts[label].update(words)
            self.vocab.update(words)

    def predict(self, words: list[str]) -> tuple[str, float]:
        total_docs = sum(self.class_counts.values())
        scores: dict[str, float] = {}
        v = len(self.vocab)
        for label, n in self.class_counts.items():
            counts = self.word_counts[label]
            denom = sum(counts.values()) + self.alpha * v
            s = math.log(n / total_docs)
            for w in words:
                if w in self.vocab:
                    s += math.log((counts[w] + self.alpha) / denom)
            scores[label] = s
        best = max(scores, key=lambda k: scores[k])
        top = scores[best]
        norm = sum(math.exp(s - top) for s in scores.values())
        return best, 1.0 / norm


class InferGenre(Block[InferGenreInput, InferGenreOutput]):
    name = "infer_genre"
    input_model = InferGenreInput
    output_model = InferGenreOutput
    settings_model = InferGenreSettings

    def run(
        self, inputs: InferGenreInput, ctx: BlockContext
    ) -> BlockResult[InferGenreOutput]:
        settings = InferGenreSettings.model_validate(ctx.settings)
        rows = ctx.store.query(
            "SELECT title_id, genre, synopsis FROM raw.titles ORDER BY title_id"
        )
        ids = [str(r["title_id"]) for r in rows]
        catalogue = {str(r["title_id"]): str(r["genre"]) for r in rows}
        synopsis = {str(r["title_id"]): str(r["synopsis"] or "") for r in rows}
        genre = dict(catalogue)
        method: dict[str, Literal["catalogue", "classifier", "model"]] = dict.fromkeys(
            ids, "catalogue"
        )
        confidence: dict[str, float] = dict.fromkeys(ids, 1.0)
        if settings.method == "classifier" and rows:
            docs = [tokens(synopsis[t]) for t in ids]
            labels = [catalogue[t] for t in ids]
            model = NaiveBayes()
            model.fit(docs, labels)
            for _ in range(
                2
            ):  # refine: relearn from the classifier's own confident calls
                guesses = [model.predict(d) for d in docs]
                labels = [
                    g if c >= settings.min_confidence else cat
                    for (g, c), cat in zip(guesses, labels, strict=True)
                ]
                model.fit(docs, labels)
            for t, d in zip(ids, docs, strict=True):
                g, c = model.predict(d)
                confidence[t] = c
                if g != catalogue[t] and c >= settings.min_confidence:
                    genre[t] = g
                    method[t] = "classifier"
        model_read = self._ask_model(
            ids, genre, method, confidence, synopsis, catalogue, settings, ctx
        )
        changed = sum(1 for t in ids if genre[t] != catalogue[t])
        wanted = ctx.store.query(
            "SELECT DISTINCT title_id FROM raw.rights_queue ORDER BY title_id"
        )
        results = [
            GenreResult(
                title_id=str(r["title_id"]),
                true_genre=genre[str(r["title_id"])],
                method=method[str(r["title_id"])],
                evidence=[
                    Evidence(
                        source="titles.csv",
                        id=str(r["title_id"]),
                        quote=synopsis[str(r["title_id"])][:200],
                    )
                ],
            )
            for r in wanted
            if str(r["title_id"]) in genre
        ]
        ctx.store.write(
            "clean.title_genre",
            [
                {
                    "title_id": t,
                    "genre": genre[t],
                    "catalogue_genre": catalogue[t],
                    "confidence": round(confidence[t], 4),
                    "method": method[t],
                }
                for t in ids
            ],
        )
        summary = f"{len(ids)} titles, {changed} genres changed from the catalogue ({settings.method}), {model_read} read by model"
        ctx.note(summary)
        return ctx.result(
            InferGenreOutput(
                results=results,
                titles_total=len(ids),
                changed=changed,
                model_read=model_read,
                summary=summary,
            )
        )

    @staticmethod
    def _ask_model(
        ids: list[str],
        genre: dict[str, str],
        method: dict[str, Literal["catalogue", "classifier", "model"]],
        confidence: dict[str, float],
        synopsis: dict[str, str],
        catalogue: dict[str, str],
        settings: InferGenreSettings,
        ctx: BlockContext,
    ) -> int:
        if not settings.use_model or settings.max_model_calls == 0:
            return 0
        if ctx.model is None:
            ctx.note(
                "use_model is on but no model is configured: keeping the classifier's genres"
            )
            return 0
        unsure = [t for t in ids if confidence[t] < settings.min_confidence]
        allowed = sorted(set(catalogue.values()))
        done = 0
        for call, start in enumerate(range(0, len(unsure), settings.batch_size)):
            if call >= settings.max_model_calls:
                break
            batch = unsure[start : start + settings.batch_size]
            lines = "\n".join(f"{t}\t{synopsis[t]}" for t in batch)
            try:
                response = ctx.model.complete(
                    [
                        {
                            "role": "system",
                            "content": "Pick the genre each synopsis belongs to. Allowed genres: "
                            + ", ".join(allowed),
                        },
                        {"role": "user", "content": lines},
                    ],
                    schema=_Picks,
                    max_tokens=2000,
                    purpose=f"genre of {len(batch)} titles",
                )
            except ModelError as exc:
                ctx.note(f"model stopped: {exc}")
                break
            for pick in response.parsed.picks:
                if pick.title_id in genre and pick.genre in allowed:
                    genre[pick.title_id] = pick.genre
                    method[pick.title_id] = "model"
                    done += 1
        return done
