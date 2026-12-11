"""`trustlens scan`: check a company's whole catalogue offline and write one verdict per item.

  trustlens scan listings.csv --images ./photos --out verdicts.csv
  TRUSTLENS_PACK=medical_supplies trustlens scan supplies.jsonl

Same row parsing as POST /api/catalogs (trustlens.ingest), then embed -> screen -> Verifier on the
borderline items. The scanned file is its own catalogue: near-duplicate photos and same-product rows
inside it are cross-checked against each other.
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from trustlens.config import get_settings
from trustlens.ingest import items_from_rows, read_rows

# below this many items the image-text similarity statistics of the file itself are too noisy to
# z-score against, so the reference catalogue's (artifacts/embeddings.npz, same embedder) are used
MIN_OWN_STATS = 50
COLUMNS = ["item_id", "title", "seller", "verdict", "trust", "stage", "verifier_tools", "injection_channels",
           "reasons"]


def scan(path: str | Path, images: str | Path | None = None, out: str | Path | None = None,
         verify: bool = True, log=print) -> dict[str, Any]:
    from trustlens.agents.verifier import verify_items
    from trustlens.engine import Catalogue

    s = get_settings()
    path = Path(path)
    image_base = Path(images) if images else path.parent
    rows = read_rows(path.read_text(encoding="utf-8", errors="ignore"), path.name)
    items = items_from_rows(rows, s.pack["name"], image_base)
    missing = [it.id for it in items if it.image_path and not Path(it.image_path).exists()]
    for it in items:
        if it.id in missing:
            it.image_path = None
    if missing:
        log(f"[scan] {len(missing)} image(s) not found under {image_base}; "
            "those items are checked on text only")
    if len({it.id for it in items}) != len(items):
        raise SystemExit("[scan] item ids must be unique (column 'id')")
    log(f"[scan] {len(items)} items from {path.name}  (pack: {s.pack['name']}, profile: {s.profile})")

    cat = Catalogue.from_items(items)
    cat.embed(batch=s.params["batch"]["embed"])
    ref = s.artifacts_dir / "embeddings.npz"
    if len(items) < MIN_OWN_STATS and ref.exists():
        cat.sim_stats = tuple(np.load(ref, allow_pickle=True)["sim_stats"].tolist())
        log(f"[scan] small file: image-text statistics taken from the reference catalogue ({ref})")
    elif len(items) < MIN_OWN_STATS:
        log("[scan] warning: small file and no reference catalogue; image-text z-scores are rough")
    cat.screen(batch=s.params["batch"]["injection"])
    border = cat.borderline()
    if verify and border:
        verify_items(cat, border, verbose=False)
    log(f"[scan] screened; Verifier ran on {len(border) if verify else 0} borderline item(s)")

    rows_out = []
    for i in cat.order:
        c, it, tr = cat.cards[i], cat.items[i], cat.traces.get(i)
        rows_out.append({
            "item_id": i, "title": it.title, "seller": it.seller or "", "verdict": c.verdict.value,
            "trust": c.trust, "stage": c.stage,
            "verifier_tools": " > ".join(t.tool for t in tr.tool_calls) if tr else "",
            "injection_channels": ",".join(sorted({a.channel for a in c.injections})),
            "reasons": " | ".join(c.reasons[:3]),
        })
    out = Path(out) if out else path.with_name(f"{path.stem}.verdicts.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows_out)
    counts = Counter(r["verdict"] for r in rows_out)
    summary = {"items": len(rows_out), "trusted": counts.get("trusted", 0),
               "suspicious": counts.get("suspicious", 0), "quarantined": counts.get("quarantined", 0),
               "verified": len(border) if verify else 0, "out": str(out)}
    log(f"[scan] {summary['trusted']} trusted, {summary['suspicious']} suspicious, "
        f"{summary['quarantined']} quarantined -> {out}")
    return summary
