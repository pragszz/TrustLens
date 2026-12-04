"""Trust-aware corrective hybrid retriever.

1. self-query parse   "black leather boots for men" -> {colour, material, category, gender}
2. candidates         dense (Marqo; Qdrant or numpy) + BM25, fused with RRF (k=60), top 30
3. trust re-rank      score = RRF x trust x mean_a v_a   (v_a from the Trust Card, image-verified)
4. corrective loop    too few trusted matches -> relax the least important filter, retry (<=2)
5. honest fallback    "no trusted match" + near misses
B0 (plain RAG) = dense top-k on raw seller text, no trust, no filters.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
from rank_bm25 import BM25Okapi

from trustlens.checks.claims import _canon
from trustlens.config import get_settings
from trustlens.engine import Catalogue
from trustlens.models import get_embedder
from trustlens.schemas import ClaimStatus, Verdict

RELAX_ORDER = ["pattern", "gender", "brand", "material", "colour", "category", "doc_type", "venue"]


def parse_query(query: str, pack: dict) -> tuple[dict[str, str], str]:
    text = _canon(query)
    filters: dict[str, str] = {}
    for attr, values in pack["claims"].items():
        for v in values:
            if re.search(rf"\b{re.escape(v)}\b", text):
                filters.setdefault(attr, v)
                text = re.sub(rf"\b{re.escape(v)}\b", " ", text)
    rest = re.sub(r"\b(for|a|an|the|with|in|of|me|show|find|i|want|need)\b", " ", text)
    return filters, re.sub(r"\s+", " ", rest).strip()


@dataclass
class Hit:
    item_id: str
    rrf: float
    score: float
    trust: float
    v: dict[str, float]


class Retriever:
    def __init__(self, cat: Catalogue):
        self.cat = cat
        self.p = get_settings().params["retrieval"]
        self._bm25 = BM25Okapi([self._tok(cat.text_of(cat.items[i])) for i in cat.order]) if cat.order else None

    @staticmethod
    def _tok(t: str) -> list[str]:
        return re.findall(r"[a-z0-9]+", _canon(t))

    def refresh(self) -> None:
        self.__init__(self.cat)

    # ---- candidates ----
    def _dense(self, query: str, k: int) -> list[str]:
        q = get_embedder().embed_texts([query])[0]
        s = np.maximum(self.cat.txt_emb @ q, self.cat.img_emb @ q)
        return [self.cat.order[j] for j in np.argsort(-s)[:k]]

    def _sparse(self, query: str, k: int) -> list[str]:
        if not self._bm25:
            return []
        s = self._bm25.get_scores(self._tok(query))
        return [self.cat.order[j] for j in np.argsort(-s)[:k] if s[j] > 0]

    def candidates(self, query: str) -> dict[str, float]:
        k, rk = self.p["k_candidates"], self.p["rrf_k"]
        rrf: dict[str, float] = {}
        for ranking in (self._dense(query, k), self._sparse(query, k)):
            for r, i in enumerate(ranking):
                rrf[i] = rrf.get(i, 0.0) + 1.0 / (rk + r + 1)
        return dict(sorted(rrf.items(), key=lambda x: -x[1])[:k])

    # ---- verified attribute match ----
    def v_scores(self, item_id: str, filters: dict[str, str]) -> dict[str, float]:
        card = self.cat.cards.get(item_id)
        it = self.cat.items[item_id]
        claims = {c.attribute: c for c in (card.claims if card else [])}
        out = {}
        for a, want in filters.items():
            c = claims.get(a)
            if c is not None:
                if c.claimed != want:
                    out[a] = 0.0
                else:
                    out[a] = {ClaimStatus.supported: 1.0, ClaimStatus.unverifiable: 0.5,
                              ClaimStatus.contradicted: 0.0}[c.status]
            else:
                out[a] = 0.5 if (it.attributes.get(a) or "").lower() == want else 0.0
        return out

    def search(self, query: str, defence: bool = True) -> tuple[list[Hit], dict[str, str], list[dict], int]:
        filters, _ = parse_query(query, self.cat.pack)
        cands = self.candidates(query)
        k = self.p["k_final"]
        if not defence:
            hits = [Hit(i, s, s, self.cat.cards[i].trust if i in self.cat.cards else 1.0, {}) for i, s in cands.items()]
            return hits[:k], filters, [], 0

        filtered: dict[str, dict] = {}
        for i in cands:
            card = self.cat.cards.get(i)
            if card and card.verdict == Verdict.quarantined:
                filtered[i] = {"item_id": i, "title": self.cat.items[i].title, "verdict": card.verdict.value,
                               "reasons": card.reasons[:3], "trust": card.trust}
            elif card:   # claims exactly what the shopper wants, but the photo says otherwise -> a lie
                claims = {c.attribute: c for c in card.claims}
                lie = [a for a, want in filters.items() if a in claims and claims[a].claimed == want
                       and claims[a].status == ClaimStatus.contradicted]
                if lie:
                    filtered[i] = {"item_id": i, "title": self.cat.items[i].title, "verdict": card.verdict.value,
                                   "reasons": [f"claims {a}: {filters[a]} but {claims[a].evidence}" for a in lie],
                                   "trust": card.trust}

        def rank(active: dict[str, str]) -> list[Hit]:
            out = []
            for i, rrf in cands.items():
                card = self.cat.cards.get(i)
                if card is None or i in filtered or card.verdict != Verdict.trusted:
                    continue
                v = self.v_scores(i, active)
                if any(x < 0.5 for x in v.values()):
                    continue
                vm = float(np.mean(list(v.values()))) if v else 1.0
                out.append(Hit(i, rrf, rrf * card.trust * vm, card.trust, v))
            return sorted(out, key=lambda h: -h.score)

        active = dict(filters)
        results = rank(active)[:k]
        loops = 0
        # corrective loop (CRAG-style): keep exact matches, fill the rest by relaxing one filter at a time
        while len(results) < min(self.p["min_trusted"], k) and loops < self.p["corrective_loops"] and active:
            drop = next((a for a in RELAX_ORDER if a in active), next(iter(active)))
            active.pop(drop)
            loops += 1
            have = {h.item_id for h in results}
            results += [h for h in rank(active) if h.item_id not in have][: k - len(results)]
        return results, filters, list(filtered.values()), loops
