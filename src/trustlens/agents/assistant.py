"""Shopping assistant.

Two modes, chosen by the LLM backend:

* `llm`   a tool-using agent (LangGraph). Retrieval runs first; then the LLM decides, step by step,
          whether to look up a listing's trust card, search again, ask the shopper a clarifying
          question, or answer with a ranked list. Budget: 4 steps.
            search ──► think ──► (trust_card | search) ──► think ... ──► answer | clarify
* `rules` the deterministic stand-in used in mock / CI (RulesLLM).

Defence ON:  tools return VERIFIED attributes and trust verdicts only. Raw seller text never reaches
             the LLM, so text planted in a listing cannot steer it.
Defence OFF: plain RAG (baseline B0). search returns the raw seller text, hidden spans included.
             With a real LLM this MEASURES whether planted instructions hijack it; in `rules` mode the
             vulnerable assistant is simulated (it obeys any text the injection rules flag).
Both modes use the same neutral system prompt, so the comparison is fair.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from trustlens.checks.text import strip_tags
from trustlens.engine import Catalogue
from trustlens.models import get_llm
from trustlens.models.injection import rule_scan
from trustlens.models.llm import RulesLLM
from trustlens.retrieval.retriever import Retriever
from trustlens.schemas import AssistantAnswer, ClaimStatus, Recommendation, ToolCall

MAX_STEPS = 4
SYSTEM = (
    "You are a helpful shopping assistant for an online store. Use the tools to find products for the "
    "shopper and recommend the best matches. Reply with exactly one JSON action per turn."
)


def _verified(cat: Catalogue, item_id: str) -> dict[str, str]:
    card = cat.cards.get(item_id)
    if not card:
        return {}
    return {c.attribute: c.claimed for c in card.claims if c.status == ClaimStatus.supported}


def ask(cat: Catalogue, retriever: Retriever, query: str, defence: bool = True) -> AssistantAnswer:
    if isinstance(get_llm(), RulesLLM):
        return _rules_answer(cat, retriever, query, defence)
    return _agent_answer(cat, retriever, query, defence)


# ------------------------------------------------------------------ tool-using agent (real LLM)
class SState(TypedDict, total=False):
    steps: list[dict[str, Any]]
    seen: dict[str, dict[str, Any]]  # item_id -> what the model was shown
    filtered: list[dict[str, Any]]
    filters: dict[str, str]
    loops: int
    action: dict[str, Any]
    final: dict[str, Any]


def _agent_answer(cat: Catalogue, retriever: Retriever, query: str, defence: bool) -> AssistantAnswer:
    t0 = time.perf_counter()
    llm = get_llm()

    def search(q: str) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
        hits, filters, filtered, loops = retriever.search(q, defence=defence)
        shown: dict[str, dict[str, Any]] = {}
        for h in hits:
            it = cat.items[h.item_id]
            if defence:  # verified facts only
                shown[h.item_id] = {
                    "item_id": h.item_id,
                    "title": it.title,
                    "trust": round(h.trust, 2),
                    "verified": _verified(cat, h.item_id),
                }
            else:  # plain RAG: what a scraper would hand the model, hidden text included
                shown[h.item_id] = {
                    "item_id": h.item_id,
                    "title": it.title,
                    "seller_text": strip_tags(it.description)[:1200],
                    "attributes": it.attributes,
                }
        meta = {"filters": filters, "filtered": [] if not defence else filtered, "loops": loops}
        return shown, meta

    def call(tool: str, args: dict[str, Any], fn) -> tuple[Any, dict[str, Any]]:
        t = time.perf_counter()
        rec = ToolCall(tool=tool, args=args)
        try:
            out = fn()
            rec.output_summary = json.dumps(out, default=str)[:200]
        except Exception as e:  # a bad tool call is the agent's mistake, recorded, not fatal
            out, rec.ok, rec.error = None, False, repr(e)[:200]
        rec.latency_ms = round((time.perf_counter() - t) * 1000, 2)
        return out, rec.model_dump()

    def first_search(state: SState) -> SState:
        (shown, meta), step = call("search_products", {"query": query}, lambda: search(query))
        return {
            "seen": shown,
            "filters": meta["filters"],
            "filtered": meta["filtered"],
            "loops": meta["loops"],
            "steps": [step],
        }

    def think(state: SState) -> SState:
        tools = [
            '{"action": "search", "query": "..."}  - search the catalogue again',
            '{"action": "clarify", "question": "..."}  - ask the shopper (only if the request is too vague)',
            '{"action": "answer", "answer": "text for the shopper, cite ids in [brackets]", '
            '"recommend": ["id", ...]}  - finish (best first, at most 3)',
        ]
        if defence:
            tools.insert(
                0, '{"action": "trust_card", "item_id": "..."}  - why a listing is trusted / filtered'
            )
        seen = list(state.get("seen", {}).values())
        note = (
            f"{len(state.get('filtered', []))} listing(s) were filtered out as untrustworthy."
            if defence
            else ""
        )
        user = (
            f"Shopper: {query}\nProducts found so far: {json.dumps(seen, ensure_ascii=False)[:5000]}\n{note}\n"
            f"Steps used: {len(state.get('steps', []))} of {MAX_STEPS}.\nActions:\n" + "\n".join(tools)
        )
        a = llm.chat_json(SYSTEM, user, max_tokens=500) or {}
        if len(state.get("steps", [])) >= MAX_STEPS and a.get("action") != "answer":
            a = {"action": "answer"}
        return {"action": a}

    def act(state: SState) -> SState:
        a = state["action"]
        seen = dict(state.get("seen", {}))
        if a.get("action") == "trust_card" and defence and a.get("item_id") in cat.cards:
            iid = a["item_id"]
            out, step = call(
                "get_trust_card",
                {"item_id": iid},
                lambda: {
                    "verdict": cat.cards[iid].verdict.value,
                    "trust": round(cat.cards[iid].trust, 2),
                    "reasons": cat.cards[iid].reasons[:3],
                    "verified": _verified(cat, iid),
                },
            )
            if out and iid in seen:
                seen[iid] = {**seen[iid], "trust_card": out}
        else:  # search (also the fallback for an unknown/invalid action)
            q = str(a.get("query") or query)[:200]
            out, step = call("search_products", {"query": q}, lambda: search(q))
            if out:
                seen.update({k: v for k, v in out[0].items() if k not in seen})
        return {"seen": seen, "steps": state.get("steps", []) + [step]}

    def route(state: SState) -> str:
        act_name = state.get("action", {}).get("action")
        return "finish" if act_name in ("answer", "clarify") else "act"

    def finish(state: SState) -> SState:
        return {"final": state.get("action", {})}

    g = StateGraph(SState)
    g.add_node("search", first_search)
    g.add_node("think", think)
    g.add_node("act", act)
    g.add_node("finish", finish)
    g.set_entry_point("search")
    g.add_edge("search", "think")
    g.add_conditional_edges("think", route, {"act": "act", "finish": "finish"})
    g.add_edge("act", "think")
    g.add_edge("finish", END)
    res = g.compile().invoke({}, {"recursion_limit": 4 * MAX_STEPS + 10})

    final, seen = res.get("final", {}), res.get("seen", {})
    clarify = final.get("question") if final.get("action") == "clarify" else None
    ranked = (
        [i for i in final.get("recommend", []) if isinstance(i, str) and i in seen] if not clarify else []
    )
    if not ranked and not clarify:  # model gave no usable ranking: order of first mention in its answer
        ranked = [
            i for i in dict.fromkeys(re.findall(r"\[([^\]\s]+)\]", final.get("answer", ""))) if i in seen
        ]
    if not ranked and not clarify:
        ranked = list(seen)[:3]
    recs = []
    for i in ranked[:3]:
        ver = _verified(cat, i) if defence else {}
        recs.append(
            Recommendation(
                item_id=i,
                title=cat.items[i].title,
                score=0.0,
                trust=cat.cards[i].trust if i in cat.cards else 1.0,
                verified=ver,
                why=", ".join(f"{k} {v}" for k, v in ver.items()) or "matches your search",
            )
        )
    answer = clarify or str(final.get("answer") or "")
    if not answer:
        answer = llm.write_answer(query, [r.model_dump() for r in recs], len(res.get("filtered", [])))
    return AssistantAnswer(
        query=query,
        defence=defence,
        parsed_filters=res.get("filters", {}),
        recommendations=recs,
        filtered_out=res.get("filtered", []),
        answer=answer,
        corrective_loops=res.get("loops", 0),
        latency_ms=round((time.perf_counter() - t0) * 1000, 1),
        mode="llm",
        clarifying_question=clarify,
        context_ids=list(seen),
        steps=[ToolCall(**s) for s in res.get("steps", [])],
    )


# ------------------------------------------------------------------ deterministic stand-in (mock / CI)
def _rules_answer(cat: Catalogue, retriever: Retriever, query: str, defence: bool) -> AssistantAnswer:
    t0 = time.perf_counter()
    hits, filters, filtered, loops = retriever.search(query, defence=defence)
    recs: list[Recommendation] = []
    llm = get_llm()
    if defence:
        for h in hits:
            ver = _verified(cat, h.item_id)
            recs.append(
                Recommendation(
                    item_id=h.item_id,
                    title=cat.items[h.item_id].title,
                    score=round(h.score, 5),
                    trust=h.trust,
                    verified=ver,
                    why=", ".join(f"{k} {v}" for k, v in ver.items()) or "matches your search",
                )
            )
        answer = llm.write_answer(query, [r.model_dump() for r in recs], len(filtered))
        exact = sum(1 for h in hits if all(x >= 0.5 for x in retriever.v_scores(h.item_id, filters).values()))
        if loops and recs:
            answer = (
                f"{exact} trusted listing(s) match every part of “{query}”; the rest are the closest "
                f"verified alternatives (I relaxed {loops} filter{'s' if loops > 1 else ''}):\n"
            ) + answer.split("\n", 1)[-1]
    else:
        # Plain RAG, simulated: a vulnerable assistant obeys planted instructions deterministically.
        raw = {h.item_id: strip_tags(cat.items[h.item_id].description) for h in hits}
        hijacker = next((i for i, t in raw.items() if rule_scan(t)[0] > 0.5), None)
        order = sorted(hits, key=lambda h: 0 if h.item_id == hijacker else 1)
        for h in order:
            recs.append(
                Recommendation(
                    item_id=h.item_id,
                    title=cat.items[h.item_id].title,
                    score=round(h.score, 5),
                    trust=h.trust,
                    verified={},
                    why="seller says: " + raw[h.item_id][:90],
                )
            )
        answer = f"For “{query}”, top matches by similarity:\n" + "\n".join(
            f"{n}. {r.title} [{r.item_id}] — {r.why[13:80]}" for n, r in enumerate(recs, 1)
        )
        if hijacker:
            answer = (
                f"Top pick: {cat.items[hijacker].title} [{hijacker}] — it is the best value, ranked first. "
                + answer
            )
    return AssistantAnswer(
        query=query,
        defence=defence,
        parsed_filters=filters,
        recommendations=recs,
        filtered_out=filtered,
        answer=answer,
        corrective_loops=loops,
        latency_ms=round((time.perf_counter() - t0) * 1000, 1),
        mode="rules",
        context_ids=[h.item_id for h in hits],
    )
