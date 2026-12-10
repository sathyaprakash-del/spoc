"""Read RSS and Atom feeds into plain items. Feed text is untrusted: it is cut, tag-stripped and
never executed or followed.

A regex pass, not an XML parser: feeds are often cut at the size cap (so they are not valid XML),
carry undeclared namespaces, or hold CDATA. Nothing is expanded, so entity tricks have no effect."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

_ITEM = re.compile(r"<(item|entry)\b[^>]*>(.*?)</\1>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
_CDATA = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)


@dataclass(frozen=True)
class FeedItem:
    title: str
    link: str
    published: str
    summary: str


def _text(value: str, limit: int) -> str:
    value = _CDATA.sub(lambda m: m.group(1), value)
    value = html.unescape(_TAG.sub(" ", html.unescape(value)))
    return re.sub(r"\s+", " ", value).strip()[:limit]


def _field(block: str, *names: str) -> str:
    for name in names:
        match = re.search(rf"<{name}\b[^>]*>(.*?)</{name}>", block, re.S | re.I)
        if match:
            return match.group(1)
    return ""


def _link(block: str) -> str:
    href = re.search(r"<link\b[^>]*\bhref=[\"']([^\"']+)[\"']", block, re.I)
    if href:
        return html.unescape(href.group(1)).strip()
    text = _CDATA.sub(lambda m: m.group(1), _field(block, "link", "guid"))
    return html.unescape(text).strip()


def parse_feed(text: str, limit: int = 25) -> list[FeedItem]:
    items: list[FeedItem] = []
    for match in _ITEM.finditer(text):
        block = match.group(2)
        link = _link(block)
        if not link.startswith(("http://", "https://")):
            link = ""
        items.append(
            FeedItem(
                title=_text(_field(block, "title"), 200),
                link=link[:300],
                published=_text(_field(block, "pubDate", "published", "updated"), 40),
                summary=_text(_field(block, "description", "summary"), 300),
            )
        )
        if len(items) >= limit:
            break
    return items
