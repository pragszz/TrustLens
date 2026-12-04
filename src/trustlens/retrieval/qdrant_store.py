"""Qdrant persistence for vectors + Trust Cards (named vectors `image` and `text`).

QDRANT_URL set  -> the qdrant container (Laptop 2).  Unset -> embedded local mode under
artifacts/qdrant (no server needed: CI and quick starts)."""
from __future__ import annotations

import uuid

from trustlens.config import get_settings
from trustlens.engine import Catalogue

COLLECTION = "trustlens_items"


def client():
    from qdrant_client import QdrantClient

    s = get_settings()
    if s.qdrant_url:
        return QdrantClient(url=s.qdrant_url, timeout=30)
    return QdrantClient(path=str(s.artifacts_dir / "qdrant"))


def upsert_catalogue(cat: Catalogue, batch: int = 256) -> int:
    from qdrant_client.models import Distance, PointStruct, VectorParams

    qc = client()
    dim = int(cat.txt_emb.shape[1])
    if qc.collection_exists(COLLECTION):
        qc.delete_collection(COLLECTION)
    qc.create_collection(COLLECTION, vectors_config={"image": VectorParams(size=dim, distance=Distance.COSINE),
                                                     "text": VectorParams(size=dim, distance=Distance.COSINE)})
    pts = []
    for k, i in enumerate(cat.order):
        card = cat.cards.get(i)
        payload = {"item_id": i, **cat.items[i].attributes,
                   "verdict": card.verdict.value if card else "unknown", "trust": card.trust if card else None,
                   "trust_card": card.model_dump(mode="json") if card else None}
        pts.append(PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, i)),
                               vector={"image": cat.img_emb[k].tolist(), "text": cat.txt_emb[k].tolist()},
                               payload=payload))
    for s in range(0, len(pts), batch):
        qc.upsert(COLLECTION, pts[s:s + batch])
    n = qc.count(COLLECTION).count
    qc.close()
    return n
