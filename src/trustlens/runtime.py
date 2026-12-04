"""Process-wide runtime shared by the API and the MCP server: one catalogue, one retriever.

On first start with no artifacts it bootstraps itself (sample data -> full pipeline), so
`docker compose up` on a fresh laptop shows a working app within a minute."""
from __future__ import annotations

import threading

from trustlens.config import get_settings
from trustlens.engine import Catalogue
from trustlens.retrieval.retriever import Retriever

_lock = threading.RLock()
_cat: Catalogue | None = None
_ret: Retriever | None = None


def bootstrap() -> None:
    from trustlens.pipeline import stages

    s = get_settings()
    if not (s.artifacts_dir / "trust_cards.jsonl").exists():
        stages.main(["sample", "poison", "embed", "screen", "verify", "calibrate", "index", "queries", "evaluate"])


def catalogue() -> Catalogue:
    global _cat, _ret
    with _lock:
        if _cat is None:
            bootstrap()
            _cat = Catalogue.load()
            _ret = Retriever(_cat)
        return _cat


def retriever() -> Retriever:
    catalogue()
    assert _ret is not None
    return _ret


def refresh_retriever() -> None:
    with _lock:
        if _ret is not None:
            _ret.refresh()


def persist() -> None:
    with _lock:
        if _cat is not None:
            _cat.save()


def reset() -> None:
    global _cat, _ret
    with _lock:
        _cat, _ret = None, None
