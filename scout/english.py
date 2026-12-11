"""English names for the trend files.

The live trends come in Tamil and Telugu: a topic is often named in its own script. The files the pipeline reads
(data/out/output) are English only, so each such name gets an English form: the usual English spelling of a person or
a place, or a transliteration. A model writes it once; the answer is kept in live/english_names.json, so a rebuild
gives the same names and needs no model.
"""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from contract.model import Model, ModelError


def is_latin(text: str) -> bool:
    """True when every letter in the text is a Latin letter (digits, spaces and punctuation are fine)."""
    return all(unicodedata.name(c, "").startswith("LATIN") for c in text if c.isalpha())


class _Item(BaseModel):
    index: int
    english: str


class _Names(BaseModel):
    items: list[_Item]


def english_names(
    names: Iterable[str],
    cache: Path,
    model: Model | None,
    batch: int = 20,
    *,
    any_language: bool = False,
    context: dict[str, str] | None = None,
) -> dict[str, str]:
    """name -> English form, for every name that is not Latin already. A name with no known English form is left out.

    any_language: also send names in Latin letters (a Spanish headline is Latin but not English); the model gives an
    English one back, or the same text when it is English already. context: a line that tells what a short name is about
    (the headline beside a search), so "pension" is not read as "feather"."""
    known: dict[str, str] = {}
    if cache.is_file():
        known = {
            str(k): str(v)
            for k, v in json.loads(cache.read_text(encoding="utf-8")).items()
        }
    todo = sorted(
        {
            n
            for n in names
            if n
            and (any_language or not is_latin(n))
            and (n not in known or not is_latin(known[n]))
        }
    )
    if todo and model is not None:
        for start in range(0, len(todo), batch):
            chunk = todo[start : start + batch]
            ctx = context or {}
            numbered = "\n".join(
                f"{i}\t{n}" + (f"\t(context: {ctx[n]})" if n in ctx else "")
                for i, n in enumerate(chunk)
            )
            try:
                reply: Any = model.complete(
                    [
                        {
                            "role": "system",
                            "content": "Each line is an index, a tab and a name or title written in an Indian script (Tamil, Telugu "
                            "or another). Give its English form: the usual English spelling for a person, place or film, a "
                            "transliteration for any other name, and a short English translation for a sentence or headline; a line "
                            "that is English already comes back unchanged. A line may end with a context in brackets: it only helps "
                            "you choose the meaning, do not translate it. Use plain Latin letters only, no script. Answer for every index.",
                        },
                        {"role": "user", "content": numbered},
                    ],
                    schema=_Names,
                    max_tokens=4000,
                    purpose=f"English names of {len(chunk)} topics",
                )
            except ModelError:
                break
            for item in reply.parsed.items:
                if (
                    0 <= item.index < len(chunk)
                    and item.english.strip()
                    and is_latin(item.english)
                ):
                    known[chunk[item.index]] = " ".join(
                        item.english.replace(",", " ").split()
                    )
        cache.write_text(
            json.dumps(dict(sorted(known.items())), ensure_ascii=False, indent=1)
            + "\n",
            encoding="utf-8",
        )
    return {n: known[n] for n in known if is_latin(known[n])}
