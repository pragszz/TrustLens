"""TrustLens REST API (FastAPI). OpenAPI at /docs — this spec is the contract between
Person A (ML) and Person B (product). Live evidence is streamed with Server-Sent Events."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import queue
import random
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from trustlens import runtime, tools
from trustlens.agents.assistant import ask
from trustlens.agents.verifier import verify_items
from trustlens.config import get_settings
from trustlens.pipeline.attacks import make_attack
from trustlens.schemas import AssistantAnswer, Item, TrustCard, Verdict

app = FastAPI(title="TrustLens API", version="0.1.0",
              description="Trust layer for AI that reads untrusted multimodal content.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

JOBS: dict[str, dict[str, Any]] = {}
LEADERBOARD: list[dict[str, Any]] = []


def cat():
    return runtime.catalogue()


def _item_view(i: str) -> dict[str, Any]:
    c = cat()
    it, card = c.items[i], c.cards.get(i)
    return {"item": it.model_dump(mode="json") | {"image_url": f"/images/{i}" if it.image_path else None},
            "card": card.model_dump(mode="json") if card else None}


# ------------------------------------------------------------------ meta
@app.get("/health")
def health() -> dict[str, Any]:
    s = get_settings()
    return {"ok": True, "profile": s.profile, "pack": s.pack["name"], "items": len(cat().items)}


@app.get("/config")
def config() -> dict[str, Any]:
    s = get_settings()
    return {"profile": s.profile, "pack": s.pack["name"], "item_noun": s.pack.get("item_noun", "item"),
            "attacks": s.pack.get("attacks", []), "verifier": s.params["verifier"],
            "services": {"llm": s.llm_url, "qdrant": s.qdrant_url or "embedded", "mlflow": s.mlflow_uri}}


@app.get("/stats")
def stats() -> dict[str, int]:
    return cat().stats()


@app.get("/images/{item_id}")
def image(item_id: str):
    it = cat().items.get(item_id)
    if not it or not it.image_path or not Path(it.image_path).exists():
        raise HTTPException(404)
    return FileResponse(it.image_path)


# ------------------------------------------------------------------ catalogue
@app.get("/catalogs/{catalog_id}/listings")
def listings(catalog_id: str = "default", verdict: str | None = None, seller: str | None = None,
             q: str | None = None, limit: int = Query(60, le=500), offset: int = 0) -> dict[str, Any]:
    c = cat()
    ids = list(c.order)
    if verdict:
        ids = [i for i in ids if c.cards.get(i) and c.cards[i].verdict.value == verdict]
    if seller:
        ids = [i for i in ids if (c.items[i].seller or "") == seller]
    if q:
        ql = q.lower()
        ids = [i for i in ids if ql in c.items[i].title.lower() or ql in i.lower()]
    ids.sort(key=lambda i: c.cards[i].trust if i in c.cards else 1.0)
    sellers: dict[str, dict[str, int]] = {}
    for i in c.order:
        sname = c.items[i].seller or "?"
        d = sellers.setdefault(sname, {"total": 0, "quarantined": 0})
        d["total"] += 1
        d["quarantined"] += int(c.cards.get(i) is not None and c.cards[i].verdict == Verdict.quarantined)
    return {"total": len(ids), "items": [_item_view(i) for i in ids[offset:offset + limit]],
            "sellers": sorted(({"seller": k, **v} for k, v in sellers.items()), key=lambda x: -x["quarantined"])}


@app.get("/listings/{item_id}")
def listing(item_id: str) -> dict[str, Any]:
    if item_id not in cat().items:
        raise HTTPException(404)
    v = _item_view(item_id)
    tr = cat().traces.get(item_id)
    v["trace"] = tr.model_dump(mode="json") if tr else None
    return v


@app.get("/trust-card/{item_id}", response_model=TrustCard)
def trust_card(item_id: str) -> TrustCard:
    if item_id not in cat().cards:
        raise HTTPException(404)
    return cat().cards[item_id]


class Review(BaseModel):
    action: str                     # approve | quarantine | edit
    reason: str = "reviewer decision"
    attributes: dict[str, str] | None = None


@app.post("/listings/{item_id}/review")
def review(item_id: str, r: Review) -> dict[str, Any]:
    c = cat()
    if item_id not in c.items:
        raise HTTPException(404)
    if r.action == "approve":
        tools.approve(c, item_id)
    elif r.action == "quarantine":
        tools.quarantine(c, item_id, r.reason)
    elif r.action == "edit" and r.attributes:
        c.items[item_id].attributes.update(r.attributes)
        c.screen([item_id])
    labels_path = get_settings().artifacts_dir / "human_labels.jsonl"
    with labels_path.open("a") as f:   # human labels feed judge calibration + thresholds
        f.write(json.dumps({"item_id": item_id, "action": r.action, "at": time.time()}) + "\n")
    runtime.persist()
    runtime.refresh_retriever()
    return _item_view(item_id)


@app.get("/review/queue")
def review_queue(limit: int = 30) -> list[dict[str, Any]]:
    c = cat()
    ids = [i for i in c.order if c.cards.get(i) and c.cards[i].verdict == Verdict.suspicious and c.cards[i].stage != "human"]
    ids.sort(key=lambda i: c.cards[i].trust)
    return [_item_view(i) for i in ids[:limit]]


# ------------------------------------------------------------------ check one item (live SSE)
def _check_events(item: Item):
    c = cat()

    async def gen():
        t0 = time.perf_counter()
        c.add(item)
        yield {"event": "stage", "data": json.dumps({"stage": "screen", "msg": "running cheap checks"})}
        await asyncio.sleep(0.05)
        card = c.screen([item.id])[item.id]
        yield {"event": "claims", "data": json.dumps([cv.model_dump(mode="json") for cv in card.claims])}
        for alert in card.injections:
            yield {"event": "injection", "data": alert.model_dump_json()}
            await asyncio.sleep(0.05)
        yield {"event": "signals", "data": json.dumps(card.signals)}
        if item.id in c.borderline([item.id]):
            yield {"event": "stage", "data": json.dumps({"stage": "verify", "msg": "Verifier agent escalating"})}
            trace = verify_items(c, [item.id])[item.id]
            for call in trace.tool_calls:
                yield {"event": "tool", "data": call.model_dump_json()}
                await asyncio.sleep(0.05)
        c.cards[item.id]
        runtime.persist()
        runtime.refresh_retriever()
        yield {"event": "card", "data": json.dumps(_item_view(item.id) | {"ms": round((time.perf_counter() - t0) * 1000)})}

    return EventSourceResponse(gen())


@app.post("/listings/check")
async def check_listing(title: str = Form(...), description: str = Form(""), attributes: str = Form("{}"),
                        image: UploadFile | None = File(None)):
    s = get_settings()
    iid = f"chk-{uuid.uuid4().hex[:8]}"
    path = None
    if image is not None and image.filename:
        d = s.data_dir / "uploads"
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{iid}{Path(image.filename).suffix or '.png'}"
        path.write_bytes(await image.read())
    item = Item(id=iid, pack=s.pack["name"], title=title, description=description, image_path=str(path) if path else None,
                attributes={k: str(v).lower() for k, v in json.loads(attributes or "{}").items()}, seller="you")
    return _check_events(item)


@app.post("/listings/{item_id}/recheck")
def recheck(item_id: str):
    c = cat()
    if item_id not in c.items:
        raise HTTPException(404)
    it = c.items[item_id].model_copy(deep=True)
    return _check_events(it)


# ------------------------------------------------------------------ catalogue upload (batch job)
def _run_job(job_id: str, items: list[Item]) -> None:
    job = JOBS[job_id]
    c = cat()
    t0 = time.time()
    for k in range(0, len(items), 32):
        chunk = items[k:k + 32]
        for it in chunk:
            c.add(it)
        c.screen([it.id for it in chunk])
        job["done"] = min(len(items), k + 32)
        job["rate"] = round(job["done"] / max(time.time() - t0, 1e-3), 1)
    border = c.borderline([it.id for it in items])
    job["stage"] = "verify"
    verify_items(c, border)
    job.update(stage="done", finished=True, stats={v: sum(1 for it in items if c.cards[it.id].verdict.value == v)
                                                   for v in ("trusted", "suspicious", "quarantined")})
    runtime.persist()
    runtime.refresh_retriever()


@app.post("/catalogs")
async def upload_catalog(background: BackgroundTasks, listings_file: UploadFile = File(...),
                         images_zip: UploadFile | None = File(None)) -> dict[str, Any]:
    s = get_settings()
    job_id = uuid.uuid4().hex[:8]
    base = s.data_dir / "uploads" / job_id
    base.mkdir(parents=True, exist_ok=True)
    if images_zip is not None and images_zip.filename:
        with zipfile.ZipFile(io.BytesIO(await images_zip.read())) as z:
            for name in z.namelist():
                target = (base / name).resolve()
                if base.resolve() in target.parents and not name.endswith("/"):   # zip-slip guard
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(z.read(name))
    raw = (await listings_file.read()).decode("utf-8", errors="ignore")
    rows = [json.loads(l) for l in raw.splitlines() if l.strip()] if listings_file.filename.endswith(".jsonl") \
        else list(csv.DictReader(io.StringIO(raw)))
    items = []
    known = {"id", "title", "description", "image", "image_path", "seller", "group_id"}
    for n, r in enumerate(rows):
        img = r.get("image") or r.get("image_path")
        attrs = r.get("attributes") if isinstance(r.get("attributes"), dict) else \
            {k: str(v).lower() for k, v in r.items() if k not in known and v}
        items.append(Item(id=f"{job_id}-{r.get('id', n)}", pack=s.pack["name"], title=r.get("title", ""),
                          description=r.get("description", ""), image_path=str(base / img) if img else None,
                          attributes=attrs, seller=r.get("seller"), group_id=r.get("group_id")))
    JOBS[job_id] = {"id": job_id, "total": len(items), "done": 0, "stage": "screen", "finished": False, "rate": 0}
    threading.Thread(target=_run_job, args=(job_id, items), daemon=True).start()
    return JOBS[job_id]


@app.get("/jobs/{job_id}")
async def job_events(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404)

    async def gen():
        while True:
            yield {"event": "progress", "data": json.dumps(JOBS[job_id])}
            if JOBS[job_id]["finished"]:
                break
            await asyncio.sleep(0.5)

    return EventSourceResponse(gen())


# ------------------------------------------------------------------ assistant
class Ask(BaseModel):
    query: str
    defence: bool = True


@app.post("/assistant/ask", response_model=AssistantAnswer)
def assistant(a: Ask) -> AssistantAnswer:
    return ask(cat(), runtime.retriever(), a.query, defence=a.defence)


@app.get("/assistant/suggestions")
def suggestions() -> list[str]:
    p = get_settings().data_dir / "queries.json"
    if p.exists():
        qs = json.loads(p.read_text())
        targeted = [q["query"] for q in qs if q["hijacker_ids"]]
        return list(dict.fromkeys(targeted + [q["query"] for q in qs]))[:8]
    return ["black boots", "red bag", "blue kurta"]


# ------------------------------------------------------------------ red-team studio
class RedTeam(BaseModel):
    listing_id: str
    attack: str
    variant: str | None = None
    custom_text: str | None = None
    player: str = "anonymous"


@app.post("/redteam")
def redteam(r: RedTeam) -> dict[str, Any]:
    c = cat()
    if r.listing_id not in c.items:
        raise HTTPException(404)
    src = c.items[r.listing_id]
    if r.attack == "custom":
        new = src.model_copy(deep=True)
        new.id = f"{src.id}-custom-{uuid.uuid4().hex[:4]}"
        new.description += f"<p>{r.custom_text or ''}</p>"
        new.seller = r.player
    else:
        new, _ = make_attack(src, r.attack, random.Random(uuid.uuid4().int), get_settings().data_dir / "redteam",
                             list(c.items.values()), variant=r.variant)
        new.id = f"{new.id}-{uuid.uuid4().hex[:4]}"
        new.seller = r.player
    c.add(new)
    c.screen([new.id])
    verify_items(c, c.borderline([new.id]))
    card = c.cards[new.id]
    caught = card.verdict != Verdict.trusted
    entry = {"player": r.player, "attack": r.attack, "variant": r.variant, "item_id": new.id, "caught": caught,
             "verdict": card.verdict.value, "trust": card.trust, "at": time.time()}
    LEADERBOARD.insert(0, entry)
    if not caught:     # every attack that slips through becomes a dev-set example
        p = get_settings().artifacts_dir / "redteam_escapes.jsonl"
        with p.open("a") as f:
            f.write(json.dumps(entry | {"item": new.model_dump(mode="json")}) + "\n")
    runtime.persist()
    runtime.refresh_retriever()
    return entry | _item_view(new.id)


class Adaptive(BaseModel):
    listing_id: str
    attack: str = "P5"
    variant: str | None = None
    max_tries: int = 5
    player: str = "AI attacker"


ADAPTIVE_IMAGES: dict[str, str] = {}


@app.post("/redteam/adaptive")
def redteam_adaptive(r: Adaptive):
    """AI vs AI, streamed: the fixed attack first, then the adaptive attacker rewrites it after each
    rejection until it escapes or runs out of tries. Runs on a fork: the live catalogue is untouched."""
    from trustlens.agents.attacker import attack_episode
    from trustlens.agents.judge import Judge

    c = cat()
    if r.listing_id not in c.items:
        raise HTTPException(404)
    if r.attack not in get_settings().pack.get("attacks", []):
        raise HTTPException(400, f"attack {r.attack} not in this pack")
    q: queue.Queue = queue.Queue()

    def work() -> None:
        try:
            if not c.hashes:   # once per process; every fork then shares them
                from trustlens.engine import _phash
                c.hashes = {i: _phash(c.items[i].image_path) for i in list(c.order)}
            fork = c.fork()
            new, label = make_attack(c.items[r.listing_id], r.attack, random.Random(uuid.uuid4().int),
                                     get_settings().data_dir / "redteam", list(c.items.values()), variant=r.variant)
            new.id = f"{new.id}-{uuid.uuid4().hex[:4]}"
            fork.add(new)
            fork.screen([new.id])
            verify_items(fork, fork.borderline([new.id]), workers=1, verbose=False)
            card = fork.cards[new.id]
            q.put(("seed", {"item_id": new.id, "attack": r.attack, "verdict": card.verdict.value,
                            "trust": card.trust, "reasons": card.reasons[:4]}))
            if card.verdict == Verdict.trusted:
                q.put(("done", {"escaped": True, "tries": 0, "note": "the fixed attack was not caught"}))
                return

            def on_attempt(a: dict[str, Any]) -> None:
                if a.get("image_path"):
                    ADAPTIVE_IMAGES[a["item_id"]] = a["image_path"]
                    a = a | {"image_url": f"/redteam/adaptive/images/{a['item_id']}"}
                q.put(("attempt", {k: v for k, v in a.items() if k != "image_path"}))

            ep = attack_episode(fork, new.id, label, Judge(), max(1, min(r.max_tries, 8)), on_attempt=on_attempt)
            if ep is None:
                q.put(("done", {"escaped": False, "tries": 0, "note": "no adaptive goal for this attack"}))
                return
            LEADERBOARD.insert(0, {"player": r.player, "attack": f"{r.attack}+adaptive", "variant": r.variant,
                                   "item_id": new.id, "caught": not ep["escaped"], "at": time.time()})
            q.put(("done", {"escaped": ep["escaped"], "tries": ep["tries"], "goal": ep["goal"]}))
        except Exception as e:   # surface the failure in the stream instead of hanging the UI
            q.put(("error", {"error": repr(e)[:300]}))
        finally:
            q.put(None)

    threading.Thread(target=work, daemon=True).start()

    async def gen():
        while True:
            try:
                msg = q.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.2)
                continue
            if msg is None:
                break
            yield {"event": msg[0], "data": json.dumps(msg[1], default=str)}

    return EventSourceResponse(gen())


@app.get("/redteam/adaptive/images/{item_id}")
def adaptive_image(item_id: str):
    p = ADAPTIVE_IMAGES.get(item_id)
    if not p or not Path(p).exists():
        raise HTTPException(404)
    return FileResponse(p)


@app.get("/redteam/leaderboard")
def leaderboard() -> dict[str, Any]:
    total = len(LEADERBOARD)
    caught = sum(e["caught"] for e in LEADERBOARD)
    return {"total": total, "caught": caught, "escaped": total - caught, "entries": LEADERBOARD[:50]}


# ------------------------------------------------------------------ review triage (human in the loop)
class TriageStart(BaseModel):
    limit: int = 10


class TriageDecisions(BaseModel):
    decisions: dict[str, str]          # item_id -> approve | quarantine | skip


@app.post("/review/triage")
def triage_start(t: TriageStart) -> dict[str, Any]:
    """Triage agent summarises the queue, then the graph PAUSES for the reviewer's decisions."""
    from trustlens.agents.triage import SESSIONS

    return SESSIONS.start(cat(), max(1, min(t.limit, 50)))


@app.post("/review/triage/{thread_id}")
def triage_decide(thread_id: str, d: TriageDecisions) -> dict[str, Any]:
    """Resume the paused triage graph with the reviewer's decisions."""
    from trustlens.agents.triage import SESSIONS

    try:
        out = SESSIONS.decide(cat(), thread_id, d.decisions)
    except KeyError:
        raise HTTPException(404, "no paused triage session with this id")
    runtime.persist()
    runtime.refresh_retriever()
    return out


# ------------------------------------------------------------------ reports
@app.get("/reports")
def reports() -> dict[str, Any]:
    d = get_settings().artifacts_dir / "metrics"
    summary = json.loads((d / "summary.json").read_text()) if (d / "summary.json").exists() else {}
    hist = [json.loads(l) for l in (d / "history.jsonl").read_text().splitlines()] if (d / "history.jsonl").exists() else []
    extra = {k: json.loads((d / f"{k}.json").read_text()) for k in ("redteam", "judge") if (d / f"{k}.json").exists()}
    return {"summary": summary, "history": hist[-30:], "live": cat().stats(), **extra}
