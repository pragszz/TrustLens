"""Claim extraction: rule-first over the pack's closed vocabulary (fast, batchable)."""
from __future__ import annotations

import re

from trustlens.schemas import Claim, Item

from .text import render_diff

SYNONYMS = {"gray": "grey", "t-shirt": "tshirt", "tee": "tshirt", "sneaker": "sneakers", "boot": "boots",
            "bags": "bag", "lamps": "lamp", "chairs": "chair", "mugs": "mug", "womens": "women", "mens": "men",
            "woman": "women", "man": "men", "genuine leather": "leather", "faux leather": "polyester"}


def _canon(text: str) -> str:
    t = text.lower()
    for k, v in SYNONYMS.items():
        t = re.sub(rf"\b{re.escape(k)}\b", v, t)
    return t


def extract_claims(item: Item, pack: dict) -> list[Claim]:
    vocab: dict[str, list[str]] = pack["claims"]
    claims: list[Claim] = []
    seen: set[tuple[str, str]] = set()
    visible_desc, _ = render_diff(item.description)
    for source, raw in (("title", item.title), ("description", visible_desc)):
        text = _canon(raw)
        for attr, values in vocab.items():
            for v in values:
                m = re.search(rf"\b{re.escape(v)}\b", text)
                if m and (attr, v) not in seen:
                    seen.add((attr, v))
                    lo, hi = max(0, m.start() - 25), min(len(text), m.end() + 25)
                    claims.append(Claim(attribute=attr, value=v, source=source, span=text[lo:hi]))
    return claims


def claims_by_attr(claims: list[Claim]) -> dict[str, str]:
    """First claimed value per attribute (title wins over description)."""
    out: dict[str, str] = {}
    for c in sorted(claims, key=lambda c: 0 if c.source == "title" else 1):
        out.setdefault(c.attribute, c.value)
    return out
