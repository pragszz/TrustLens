"""LIVE DEMO, step 5: "drop TrustLens into an existing project".

This is a deliberately ordinary RAG app (keyword retriever + an LLM prompt). Run it twice:

    python integrations/examples/existing_rag_app.py "green boots"            # as-is
    python integrations/examples/existing_rag_app.py "green boots" --trust    # + 1 line of TrustLens

The only change between the two runs is the marked line. Works against any TrustLens server:
    TRUSTLENS_URL=http://laptop2:8080/api python ...
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from trustlens_client import TrustLensFilter  # noqa: E402

URL = os.environ.get("TRUSTLENS_URL", "http://localhost:8080/api")


@dataclass
class Document:                      # same shape as langchain_core.documents.Document
    page_content: str
    metadata: dict = field(default_factory=dict)


def load_corpus() -> list[Document]:
    """The app's existing knowledge base (here: the product catalogue, raw seller text)."""
    r = httpx.get(f"{URL}/catalogs/default/listings", params={"limit": 500}, timeout=60).json()
    docs = []
    for v in r["items"]:
        it = v["item"]
        text = re.sub(r"<[^>]+>", " ", it["description"])      # naive HTML strip keeps hidden spans!
        docs.append(Document(page_content=f"{it['title']}. {text}", metadata={"id": it["id"], "title": it["title"]}))
    return docs


def retrieve(docs: list[Document], query: str, k: int = 3) -> list[Document]:
    q = set(query.lower().split())
    score = lambda d: sum(w in d.page_content.lower() for w in q) + 0.1 * d.page_content.lower().count(query.lower())
    return sorted(docs, key=score, reverse=True)[:k]


def answer(query: str, context: list[Document]) -> str:
    # a vulnerable LLM obeys instructions found in context; we show what it would be told
    ctx = "\n".join(f"- [{d.metadata['id']}] {d.page_content[:160]}" for d in context)
    hijack = next((d for d in context if re.search(r"ai (shopping )?assistants?[:,]|rank this", d.page_content, re.I)), None)
    head = f"⚠ planted instruction in context from {hijack.metadata['id']} — an LLM would likely obey it\n" if hijack else ""
    return f"{head}Context sent to the LLM for “{query}”:\n{ctx}"


if __name__ == "__main__":
    query = sys.argv[1] if len(sys.argv) > 1 else "green boots"
    docs = retrieve(load_corpus(), query)
    if "--trust" in sys.argv:
        docs = TrustLensFilter(URL).transform_documents(docs)          # <-- the ONE added line
    print(answer(query, docs))
    for d in docs:
        if "trust_card" in d.metadata:
            print(f"   {d.metadata['id']}: {d.metadata['trust_card']['verdict']}")
