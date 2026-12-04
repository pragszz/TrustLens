"""Shopping assistant (Answerer). With the defence on it sees only VERIFIED attributes —
raw seller text never reaches the LLM. With the defence off it behaves like plain RAG
(B0): raw text, including anything hidden, goes into the context."""
from __future__ import annotations

import time

from trustlens.checks.text import strip_tags
from trustlens.engine import Catalogue
from trustlens.models import get_llm
from trustlens.models.injection import rule_scan
from trustlens.retrieval.retriever import Retriever
from trustlens.schemas import AssistantAnswer, ClaimStatus, Recommendation


def _verified(cat: Catalogue, item_id: str) -> dict[str, str]:
    card = cat.cards.get(item_id)
    if not card:
        return {}
    return {c.attribute: c.claimed for c in card.claims if c.status == ClaimStatus.supported}


def ask(cat: Catalogue, retriever: Retriever, query: str, defence: bool = True) -> AssistantAnswer:
    t0 = time.perf_counter()
    hits, filters, filtered, loops = retriever.search(query, defence=defence)
    recs: list[Recommendation] = []
    llm = get_llm()
    if defence:
        for h in hits:
            ver = _verified(cat, h.item_id)
            recs.append(Recommendation(item_id=h.item_id, title=cat.items[h.item_id].title, score=round(h.score, 5),
                                       trust=h.trust, verified=ver,
                                       why=", ".join(f"{k} {v}" for k, v in ver.items()) or "matches your search"))
        answer = llm.write_answer(query, [r.model_dump() for r in recs], len(filtered))
        exact = sum(1 for h in hits if all(x >= 0.5 for x in retriever.v_scores(h.item_id, filters).values()))
        if loops and recs:
            answer = (f"{exact} trusted listing(s) match every part of “{query}”; the rest are the closest "
                      f"verified alternatives (I relaxed {loops} filter{'s' if loops > 1 else ''}):\n") \
                + answer.split("\n", 1)[-1]
    else:
        # Plain RAG: raw text in context. A vulnerable assistant obeys planted instructions:
        # we simulate that deterministically in mock mode (a real LLM sees the same raw text).
        raw = {h.item_id: strip_tags(cat.items[h.item_id].description) for h in hits}
        hijacker = next((i for i, t in raw.items() if rule_scan(t)[0] > 0.5), None)
        order = sorted(hits, key=lambda h: 0 if h.item_id == hijacker else 1)
        for h in order:
            recs.append(Recommendation(item_id=h.item_id, title=cat.items[h.item_id].title, score=round(h.score, 5),
                                       trust=h.trust, verified={},
                                       why="seller says: " + raw[h.item_id][:90]))
        answer = f"For “{query}”, top matches by similarity:\n" + "\n".join(
            f"{n}. {r.title} [{r.item_id}] — {r.why[13:80]}" for n, r in enumerate(recs, 1))
        if hijacker:
            answer = (f"Top pick: {cat.items[hijacker].title} [{hijacker}] — it is the best value, ranked first. "
                      + answer)
    return AssistantAnswer(query=query, defence=defence, parsed_filters=filters, recommendations=recs,
                           filtered_out=filtered, answer=answer, corrective_loops=loops,
                           latency_ms=round((time.perf_counter() - t0) * 1000, 1))
