"""TrustLens client SDK — drop TrustLens into an EXISTING project in one line.

    pip install httpx            # only dependency
    from trustlens_client import TrustLens, TrustLensFilter, TrustLensPostprocessor

* TrustLens               plain Python client (check / card / filter / ask)
* TrustLensFilter         LangChain document transformer: put it after any retriever
* TrustLensPostprocessor  LlamaIndex node post-processor
Each document/node is checked by id (catalogue items) or by content (anything else).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Sequence

import httpx


class TrustLens:
    def __init__(self, base_url: str = "http://localhost:8080/api", timeout: float = 120.0):
        self.base = base_url.rstrip("/")
        self.http = httpx.Client(timeout=timeout)

    # -- single item --------------------------------------------------------
    def card(self, item_id: str) -> dict[str, Any]:
        r = self.http.get(f"{self.base}/trust-card/{item_id}")
        r.raise_for_status()
        return r.json()

    def check(self, title: str, description: str = "", attributes: dict[str, str] | None = None,
              image: str | Path | None = None) -> dict[str, Any]:
        """Check content that is not in the catalogue. Returns the Trust Card (verdict, claims, evidence)."""
        files = {"image": open(image, "rb")} if image else None
        data = {"title": title, "description": description, "attributes": json.dumps(attributes or {})}
        card: dict[str, Any] = {}
        with self.http.stream("POST", f"{self.base}/listings/check", data=data, files=files) as r:
            r.raise_for_status()
            event = None
            for line in r.iter_lines():
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:") and event == "card":
                    card = json.loads(line[5:].strip())["card"]
        return card

    # -- many items ---------------------------------------------------------
    def verdict_of(self, *, item_id: str | None = None, text: str = "", title: str | None = None,
                   attributes: dict[str, str] | None = None, image: str | None = None) -> dict[str, Any]:
        if item_id:
            try:
                return self.card(item_id)
            except httpx.HTTPStatusError:
                pass
        return self.check(title=title or text[:80], description=text, attributes=attributes, image=image)

    def filter(self, items: Iterable[dict[str, Any]], allow: Sequence[str] = ("trusted",)) -> list[dict[str, Any]]:
        """items: dicts with any of id / title / description / attributes / image. Keeps allowed verdicts."""
        out = []
        for it in items:
            c = self.verdict_of(item_id=it.get("id"), text=it.get("description", ""), title=it.get("title"),
                                attributes=it.get("attributes"), image=it.get("image"))
            if c.get("verdict") in allow:
                out.append({**it, "trust_card": c})
        return out

    def ask(self, query: str, defence: bool = True) -> dict[str, Any]:
        r = self.http.post(f"{self.base}/assistant/ask", json={"query": query, "defence": defence})
        r.raise_for_status()
        return r.json()


# ---------------------------------------------------------------- LangChain
try:
    from langchain_core.documents import BaseDocumentTransformer as _LCBase
except Exception:      # LangChain not installed: still usable, duck-typed
    _LCBase = object   # type: ignore


class TrustLensFilter(_LCBase):  # type: ignore[misc]
    """Removes untrusted documents. Keeps the Trust Card in doc.metadata['trust_card'].

    docs = retriever.invoke(q); safe = TrustLensFilter(url).transform_documents(docs)
    Uses metadata keys if present: id / item_id, title, attributes, image (path).
    """

    def __init__(self, base_url: str = "http://localhost:8080/api", allow: Sequence[str] = ("trusted",)):
        self.tl, self.allow = TrustLens(base_url), tuple(allow)

    def transform_documents(self, documents: Sequence[Any], **kwargs: Any) -> list[Any]:
        kept = []
        for d in documents:
            md = getattr(d, "metadata", {}) or {}
            c = self.tl.verdict_of(item_id=md.get("id") or md.get("item_id"), text=getattr(d, "page_content", ""),
                                   title=md.get("title"), attributes=md.get("attributes"), image=md.get("image"))
            md["trust_card"] = {k: c.get(k) for k in ("verdict", "trust", "reasons")}
            if c.get("verdict") in self.allow:
                kept.append(d)
        return kept

    async def atransform_documents(self, documents: Sequence[Any], **kwargs: Any) -> list[Any]:
        return self.transform_documents(documents, **kwargs)


# ---------------------------------------------------------------- LlamaIndex
try:
    from llama_index.core.postprocessor.types import BaseNodePostprocessor as _LIBase
except Exception:
    _LIBase = object   # type: ignore


class TrustLensPostprocessor(_LIBase):  # type: ignore[misc]
    """query_engine = index.as_query_engine(node_postprocessors=[TrustLensPostprocessor(url)])"""

    def __init__(self, base_url: str = "http://localhost:8080/api", allow: Sequence[str] = ("trusted",), **kw: Any):
        if _LIBase is not object:
            super().__init__(**kw)
        object.__setattr__(self, "_tl", TrustLens(base_url))
        object.__setattr__(self, "_allow", tuple(allow))

    def _postprocess_nodes(self, nodes: list[Any], query_bundle: Any = None) -> list[Any]:
        kept = []
        for n in nodes:
            node = getattr(n, "node", n)
            md = getattr(node, "metadata", {}) or {}
            text = node.get_content() if hasattr(node, "get_content") else str(node)
            c = self._tl.verdict_of(item_id=md.get("id"), text=text, title=md.get("title"),
                                    attributes=md.get("attributes"), image=md.get("image"))
            if c.get("verdict") in self._allow:
                kept.append(n)
        return kept

    def postprocess_nodes(self, nodes: list[Any], query_bundle: Any = None, **kw: Any) -> list[Any]:
        return self._postprocess_nodes(nodes, query_bundle)
