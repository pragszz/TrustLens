"""Turn a company's catalogue file (CSV or JSON lines) into Items. One parser for every entry point:
`POST /api/catalogs` (upload) and `trustlens scan` (offline), so both read a file the same way.

Columns / keys: id, title, description, image (or image_path, relative to the images folder), seller,
group_id; `attributes` as an object (JSONL), otherwise every other non-empty column is an attribute.
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from trustlens.schemas import Item

KNOWN = {"id", "title", "description", "image", "image_path", "seller", "group_id"}


def read_rows(raw: str, filename: str) -> list[dict[str, Any]]:
    if filename.endswith(".jsonl"):
        return [json.loads(line) for line in raw.splitlines() if line.strip()]
    return list(csv.DictReader(io.StringIO(raw)))


def items_from_rows(rows: list[dict[str, Any]], pack: str, image_base: Path,
                    id_prefix: str = "") -> list[Item]:
    items = []
    for n, r in enumerate(rows):
        img = r.get("image") or r.get("image_path")
        attrs = r.get("attributes") if isinstance(r.get("attributes"), dict) else \
            {k: str(v).lower() for k, v in r.items() if k not in KNOWN and v}
        rid = r.get("id", n)
        items.append(Item(id=f"{id_prefix}-{rid}" if id_prefix else str(rid), pack=pack,
                          title=r.get("title", ""), description=r.get("description", ""),
                          image_path=str(image_base / img) if img else None,
                          attributes=attrs, seller=r.get("seller"), group_id=r.get("group_id")))
    return items
