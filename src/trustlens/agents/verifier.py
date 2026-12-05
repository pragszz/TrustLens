"""Verifier agent (LangGraph). Runs only on borderline items.

    plan ──► act ──► (budget left and plan not empty?) ──► act ... ──► finalize

The LLM only chooses WHICH deep checks to run; the numeric aggregator decides the verdict,
so text inside the item can never talk the Verifier into "trusted" (guarding the guard).
"""
from __future__ import annotations

import time
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from trustlens.config import get_settings
from trustlens.engine import Catalogue
from trustlens.models import get_llm
from trustlens.models.http import ModelServerError
from trustlens.schemas import Trace, ToolCall
from trustlens.tools import DEEP_TOOLS


class VState(TypedDict, total=False):
    item_id: str
    plan: list[str]
    done: list[str]
    calls: list[dict[str, Any]]
    budget: int


def build_verifier(cat: Catalogue, policy: str | None = None):
    s = get_settings()
    policy = policy or s.params["verifier"]["policy"]
    budget = s.params["verifier"]["budget"]
    tools = [t for t in DEEP_TOOLS if t != "nli_check" or s.pack["checks"].get("text_attr_conflict")]

    def plan(state: VState) -> VState:
        card = cat.cards[state["item_id"]]
        if policy == "rules":                       # baseline B3: every deep check, no agent
            return {"plan": list(tools), "budget": len(tools)}
        st = {"signals": card.signals, "claims": [c.model_dump() for c in card.claims],
              "ocr_hint": bool(cat.ocr.get(state["item_id"], {}).get("contrast") or
                               cat.ocr.get(state["item_id"], {}).get("downscaled"))}
        return {"plan": get_llm().choose_tools(st, tools, budget), "budget": budget}

    def act(state: VState) -> VState:
        tool = state["plan"][0]
        t0 = time.perf_counter()
        call = ToolCall(tool=tool, args={"item_id": state["item_id"]})
        try:
            out = DEEP_TOOLS[tool](cat, state["item_id"])
            call.output_summary = str(out)[:200]
        except ModelServerError:  # the model server is gone: stop the run, don't grade it as a tool error
            raise
        except Exception as e:  # tool errors are graded by agent eval (M4)
            call.ok, call.error = False, repr(e)[:200]
        call.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {"plan": state["plan"][1:], "done": state.get("done", []) + [tool],
                "calls": state.get("calls", []) + [call.model_dump()]}

    def route(state: VState) -> str:
        return "act" if state.get("plan") and len(state.get("done", [])) < state["budget"] else "finalize"

    def finalize(state: VState) -> VState:
        card = cat.rescore(state["item_id"])
        card.stage, card.tool_calls = "verify", len(state.get("done", []))
        return {}

    g = StateGraph(VState)
    g.add_node("plan", plan)
    g.add_node("act", act)
    g.add_node("finalize", finalize)
    g.set_entry_point("plan")
    g.add_conditional_edges("plan", route, {"act": "act", "finalize": "finalize"})
    g.add_conditional_edges("act", route, {"act": "act", "finalize": "finalize"})
    g.add_edge("finalize", END)
    return g.compile()


def verify_items(cat: Catalogue, ids: list[str], policy: str | None = None,
                 workers: int | None = None, verbose: bool = True) -> dict[str, Trace]:
    """Run the Verifier on each borderline item. `workers` > 1 runs items concurrently: each item
    is independent and an OpenAI-compatible server (vLLM) batches the parallel model calls."""
    import os
    import time
    from concurrent.futures import ThreadPoolExecutor

    graph = build_verifier(cat, policy)
    workers = workers or int(os.environ.get("TRUSTLENS_VERIFY_WORKERS", "1"))
    out: dict[str, Trace] = {}
    t0 = time.time()

    def one(i: str) -> Trace:
        res = graph.invoke({"item_id": i, "done": [], "calls": []})
        card = cat.cards[i]
        return Trace(item_id=i, tool_calls=[ToolCall(**c) for c in res.get("calls", [])], escalated=True,
                     final_verdict=card.verdict, reason_text="; ".join(card.reasons[:4]))

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for n, tr in enumerate(pool.map(one, ids), 1):
            cat.traces[tr.item_id] = tr
            out[tr.item_id] = tr
            _log_trace(tr)
            if verbose and (n % 25 == 0 or n == len(ids)):
                print(f"[verify] {n}/{len(ids)} items ({time.time() - t0:.0f}s)", flush=True)
    return out


def _log_trace(tr: Trace) -> None:
    """Send the trajectory to MLflow tracing when a tracking server is configured."""
    from trustlens.tracking import log_trace

    log_trace(tr)
