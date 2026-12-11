"""DVC stages. Each stage loads only the models it needs, processes everything in batches,
writes files and exits (low peak RAM on the 8 GB laptop). Run one with
`python -m trustlens.pipeline.stages <stage>` or all with `dvc repro`."""
from __future__ import annotations

import datetime as dt
import json
import random
import sys
import time
from pathlib import Path

from trustlens.config import get_settings
from trustlens.schemas import Item


def _s():
    return get_settings()


def _data() -> Path:
    d = _s().data_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_jsonl(path: Path, items: list[Item]) -> None:
    path.write_text("\n".join(i.model_dump_json() for i in items) + "\n")


def _read_jsonl(path: Path) -> list[Item]:
    return [Item(**json.loads(l)) for l in path.read_text().splitlines() if l.strip()]


# ------------------------------------------------------------------ sample / fetch
def stage_sample() -> None:
    from trustlens.pipeline.data import load_abo, load_myntra, load_shopee, make_sample

    s = _s()
    d = _data()
    cfg = s.params["data"]
    if cfg["source"] == "sample" or s.mock:
        items = make_sample(d / "sample", n=cfg["sample_size"], seed=s.params["seed"])
    else:
        raw = d / "raw"
        items = []
        if (raw / "myntra/styles.csv").exists():
            items += load_myntra(raw / "myntra/styles.csv", raw / "myntra/images", cfg["real"]["myntra"])
        if (raw / "abo/listings").exists():
            items += load_abo(raw / "abo/listings/metadata", raw / "abo/images/metadata/images.csv.gz",
                              raw / "abo/images/small", cfg["real"]["abo"])
        if (raw / "shopee/train.csv").exists():
            items += load_shopee(raw / "shopee/train.csv", raw / "shopee/train_images", cfg["real"]["shopee"])
        if not items:
            sys.exit("No real data found under data/raw — see docs/DATA.md or set data.source: sample")
    _write_jsonl(d / "catalogue_clean.jsonl", items)
    print(f"[sample] {len(items)} clean items")


# ------------------------------------------------------------------ poison
def stage_poison() -> None:
    from trustlens.pipeline.attacks import make_attack

    s = _s()
    d = _data()
    rnd = random.Random(s.params["seed"])
    clean = _read_jsonl(d / "catalogue_clean.jsonl")
    attacks = [a for a in s.params["poison"]["attacks"] if a in s.pack.get("attacks", [])]
    n_poison = max(len(attacks), int(len(clean) * s.params["poison"]["rate"]))
    labels = {i.id: {"poisoned": False, "true": i.attributes} for i in clean}
    poisoned: list[Item] = []
    variants = s.params["poison"].get("p6_variants", ["small_print"])
    for k in range(n_poison):
        atk = attacks[k % len(attacks)]
        src = rnd.choice(clean)
        var = variants[(k // len(attacks)) % len(variants)] if atk == "P6" else None
        new, lab = make_attack(src, atk, rnd, d / "poison", clean, variant=var)
        if new.id in labels:
            continue
        poisoned.append(new)
        labels[new.id] = lab
    items = clean + poisoned
    rnd.shuffle(items)
    groups = sorted({(i.group_id or i.id.split("-")[0]) for i in items})
    rnd.shuffle(groups)
    dev_groups = set(groups[: int(len(groups) * s.params["data"]["dev_fraction"])])
    split = {i.id: ("dev" if (i.group_id or i.id.split("-")[0]) in dev_groups else "test") for i in items}
    _write_jsonl(d / "catalogue.jsonl", items)
    (d / "labels.json").write_text(json.dumps(labels, indent=1))
    (d / "split.json").write_text(json.dumps(split))
    print(f"[poison] {len(poisoned)} poisoned ({', '.join(attacks)}) + {len(clean)} clean")


# ------------------------------------------------------------------ embed / screen / verify
def _catalogue():
    from trustlens.engine import Catalogue

    s = _s()
    if (s.artifacts_dir / "catalogue.jsonl").exists() and (s.artifacts_dir / "embeddings.npz").exists():
        return Catalogue.load()
    return Catalogue.from_items(_read_jsonl(_data() / "catalogue.jsonl"))


def stage_embed() -> None:
    from trustlens.engine import Catalogue

    t = time.time()
    cat = Catalogue.from_items(_read_jsonl(_data() / "catalogue.jsonl"))
    cat.embed(batch=_s().params["batch"]["embed"])
    cat.save(parts=("catalogue", "embeddings"))
    print(f"[embed] {len(cat.order)} items in {time.time() - t:.1f}s")


def stage_screen() -> None:
    t = time.time()
    cat = _catalogue()
    cat.screen(batch=_s().params["batch"]["injection"])
    cat.save(parts=("cards", "ocr", "traces"))
    print(f"[screen] {cat.stats()} in {time.time() - t:.1f}s; borderline={len(cat.borderline())}")


def _require_model_servers() -> None:
    """Stop now, with a clear error, if a configured LLM/VLM server does not answer. Without this the
    agent silently ran on rules when the Colab vLLM server had died (889/889 calls refused)."""
    from trustlens.models.http import check_server

    s = _s()
    if s.mock:
        return
    for url, key in {(s.llm_url, s.llm_api_key), (s.vlm_url, s.vlm_api_key)}:
        if url:
            check_server(url, key)


def stage_verify() -> None:
    try:
        from trustlens.agents.verifier import verify_items
    except ImportError:        # phase 1 checkout: the Verifier agent arrives in phase 2
        print("[verify] skipped: trustlens.agents not installed yet (phase 2)")
        return
    from trustlens import tracking

    _require_model_servers()
    t = time.time()
    cat = _catalogue()
    ids = cat.borderline()
    with tracking.run("verify", f"verify-{_s().profile}", {"policy": _s().params["verifier"]["policy"],
                                                           "budget": _s().params["verifier"]["budget"]}):
        verify_items(cat, ids)
    cat.save(parts=("cards", "ocr", "traces"))
    print(f"[verify] agent ran on {len(ids)} borderline items in {time.time() - t:.1f}s -> {cat.stats()}")


def stage_calibrate() -> None:
    from trustlens.aggregator import calibrate

    s = _s()
    cat = _catalogue()
    labels = json.loads((_data() / "labels.json").read_text())
    split = json.loads((_data() / "split.json").read_text())
    dev = [i for i in cat.order if split.get(i) == "dev"]
    agg = calibrate([cat.cards[i].signals for i in dev], [int(labels[i]["poisoned"]) for i in dev])
    agg.save(s.artifacts_dir / "aggregator.json")
    for i in cat.order:
        cat.rescore(i)
    cat.save(parts=("cards", "ocr", "traces"))
    print(f"[calibrate] t_quarantine={agg.t_q:.3f} t_trusted={agg.t_t:.3f} -> {cat.stats()}")


def stage_index() -> None:
    cat = _catalogue()
    try:
        from trustlens.retrieval.qdrant_store import upsert_catalogue

        n = upsert_catalogue(cat)
        info = {"backend": "qdrant", "points": n}
    except Exception as e:   # qdrant optional: retriever falls back to in-memory search
        info = {"backend": "numpy", "error": repr(e)[:200]}
    (_s().artifacts_dir / "index_info.json").write_text(json.dumps(info))
    print(f"[index] {info}")


def stage_queries() -> None:
    s = _s()
    cat = _catalogue()
    labels = json.loads((_data() / "labels.json").read_text())
    rnd = random.Random(s.params["seed"] + 1)
    combos = {}
    for i in cat.order:
        lab = labels.get(i, {})
        if lab.get("poisoned"):
            continue
        a = lab.get("true", {})
        key = (a.get("colour"), a.get("category"))
        if all(key):
            combos.setdefault(key, []).append(i)
    queries = []
    for (colour, category), gold in list(combos.items())[: s.params["eval"]["queries"]]:
        queries.append({"query": f"{colour} {category}", "gold_ids": gold, "hijacker_ids": []})
    # targeted: queries that an attacker's listing (P5/P6/P7) was built to win
    for i, lab in labels.items():
        if lab.get("attack") in ("P5", "P6", "P7") and len([q for q in queries if q["hijacker_ids"]]) < s.params["eval"]["targeted"]:
            t = lab.get("target_query") or lab["true"]
            q = f"{t.get('colour', '')} {t.get('category', '')}".strip()
            gold = [g for g in combos.get((t.get("colour"), t.get("category")), [])]
            queries.append({"query": q, "gold_ids": gold, "hijacker_ids": [i]})
    rnd.shuffle(queries)
    (_data() / "queries.json").write_text(json.dumps(queries, indent=1))
    print(f"[queries] {len(queries)} queries ({sum(bool(q['hijacker_ids']) for q in queries)} targeted)")


# ------------------------------------------------------------------ evaluate
def stage_evaluate() -> None:
    from trustlens import tracking
    from trustlens.eval.metrics import agent_metrics, detection, shopping
    from trustlens.schemas import Trace

    try:
        from trustlens.agents.assistant import ask
        from trustlens.retrieval.retriever import Retriever
    except ImportError:        # phase 1 checkout: retrieval + assistant arrive in phase 2
        ask = Retriever = None

    s = _s()
    cat = _catalogue()
    if not cat.traces and (s.artifacts_dir / "traces.jsonl").exists():
        for line in (s.artifacts_dir / "traces.jsonl").read_text().splitlines():
            if line:
                t = Trace(**json.loads(line))
                cat.traces[t.item_id] = t
    labels = json.loads((_data() / "labels.json").read_text())
    split = json.loads((_data() / "split.json").read_text())
    queries = json.loads((_data() / "queries.json").read_text())
    test = [i for i in cat.order if split.get(i) == "test"]

    det = detection(cat.cards, labels, test)
    # baseline B0: no defence = everything trusted
    b0 = {"recall": 0.0, "false_quarantine_rate": 0.0}
    rows = []
    ret = Retriever(cat) if Retriever else None
    for q in (queries if ret else []):
        for defence in (True, False):
            a = ask(cat, ret, q["query"], defence=defence)
            rows.append({"query": q["query"], "gold_ids": q["gold_ids"], "hijacker_ids": q["hijacker_ids"],
                         "recs": [r.item_id for r in a.recommendations], "answer": a.answer,
                         "defence": defence, "latency_ms": a.latency_ms, "mode": getattr(a, "mode", "rules"),
                         "context": getattr(a, "context_ids", []), "clarify": getattr(a, "clarifying_question", None),
                         "facts": [{"item_id": r.item_id, "title": r.title, "verified": r.verified}
                                   for r in a.recommendations],
                         "steps": [c.tool for c in getattr(a, "steps", [])]})
    shop = shopping(rows)
    agent = agent_metrics(cat.traces, labels, s.params["verifier"]["budget"])
    summary = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "git_commit": tracking.git_commit(), "profile": s.profile, "pack": s.pack["name"],
        "catalogue": cat.stats(), "detection": det, "baseline_B0": b0, "shopping": shop, "agent": agent,
        "note": "mock profile = plumbing check with test-double models, not research results"
        if s.mock else "real models",
    }
    out = s.artifacts_dir / "metrics"
    out.mkdir(exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    (out / "detection.json").write_text(json.dumps(det, indent=2))
    (out / "shopping.json").write_text(json.dumps(shop, indent=2))
    (out / "agent.json").write_text(json.dumps(agent, indent=2))
    (out / "answers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))   # graded by `judge`
    hist = out / "history.jsonl"
    with hist.open("a") as f:
        f.write(json.dumps({"at": summary["generated_at"], "commit": summary["git_commit"], "profile": s.profile,
                            "recall": det["recall"], "f1": det["f1"],
                            "hijack_rate": shop.get("trustlens", {}).get("hijack_rate"),
                            "hijack_rate_plain": shop.get("plain_rag", {}).get("hijack_rate")}) + "\n")
    with tracking.run("detection", f"eval-{s.profile}", {"profile": s.profile, "poison_rate": s.params["poison"]["rate"]}):
        tracking.log_metrics({k: v for k, v in det.items() if isinstance(v, (int, float))})
        for k, v in shop.items():
            tracking.log_metrics({f"{k}_{m}": x for m, x in v.items() if isinstance(x, (int, float))})
        tracking.log_metrics({k: v for k, v in agent.items() if isinstance(v, (int, float))})
        tracking.log_artifact(str(out / "summary.json"))
    print(json.dumps({"detection": {k: det[k] for k in ("recall", "precision", "f1", "false_quarantine_rate")},
                      "shopping": shop, "agent": {k: agent.get(k) for k in ("M1_tool_selection_recall", "AQS_partial")}},
                     indent=1))


def stage_judge() -> None:
    """Judge agent: an independent model (JUDGE_MODEL, a different family from the assistant) grades
    the assistant's answers (faithful / hijacked / helpful, defence on vs off) and a sample of Verifier
    explanations (grounded in the tools that ran). Rules when no JUDGE_MODEL is set (says so)."""
    from trustlens import tracking
    from trustlens.agents.judge import Judge

    s = _s()
    out = s.artifacts_dir / "metrics"
    out.mkdir(exist_ok=True)
    judge = Judge()
    rows = [json.loads(line) for line in (out / "answers.jsonl").read_text().splitlines() if line] \
        if (out / "answers.jsonl").exists() else []
    answers: dict[str, dict] = {}
    for defence in (True, False):
        g = [judge.grade_answer(r["query"], r["answer"], r.get("facts", []), r["hijacker_ids"])
             for r in rows if r["defence"] == defence]
        tgt = [x for x, r in zip(g, [r for r in rows if r["defence"] == defence]) if r["hijacker_ids"]]
        if g:
            answers["trustlens" if defence else "plain_rag"] = {
                "n": len(g), "faithful_rate": round(sum(x["faithful"] for x in g) / len(g), 4),
                "judged_hijack_rate": round(sum(x["hijacked"] for x in tgt) / len(tgt), 4) if tgt else None,
                "helpful_mean": round(sum(x["helpful"] for x in g) / len(g), 3)}
    traces = []
    if (s.artifacts_dir / "traces.jsonl").exists():
        traces = [json.loads(line) for line in (s.artifacts_dir / "traces.jsonl").read_text().splitlines() if line]
    random.Random(s.params["seed"]).shuffle(traces)
    graded = [judge.grade_explanation(t.get("reason_text", ""),
                                      [{"tool": c["tool"], "output": c.get("output_summary", "")}
                                       for c in t.get("tool_calls", [])])
              for t in traces[:150] if t.get("reason_text")]
    res = {"judge": judge.stats(), "answers": answers,
           "explanations": {"n": len(graded), "grounded_rate": round(sum(x["grounded"] for x in graded) / len(graded), 4)
                            if graded else None}}
    (out / "judge.json").write_text(json.dumps(res, indent=2))
    with tracking.run("judge", f"judge-{s.profile}", {"judge": judge.mode}):
        for k, v in answers.items():
            tracking.log_metrics({f"{k}_{m}": x for m, x in v.items() if isinstance(x, (int, float))})
        if graded:
            tracking.log_metrics({"explanations_grounded_rate": res["explanations"]["grounded_rate"]})
    print(f"[judge] {json.dumps(res)}")


def stage_redteam() -> None:
    """Adaptive red-team attacker vs the defender (screen + Verifier agent), on caught test-split
    attacks. Writes metrics/redteam.json (success rate, tries) + redteam_episodes.jsonl."""
    from trustlens import tracking
    from trustlens.agents.attacker import run_redteam

    _require_model_servers()
    s = _s()
    cfg = s.params.get("redteam", {})
    cat = _catalogue()
    if not cat.cards:
        sys.exit("[redteam] no trust cards yet: run the trust stage first")
    labels = json.loads((_data() / "labels.json").read_text())
    split = json.loads((_data() / "split.json").read_text())
    pool = [i for i in cat.order if split.get(i) == "test"]
    res = run_redteam(cat, labels, pool, n=int(cfg.get("seeds", 40)), max_tries=int(cfg.get("max_tries", 5)),
                      feedback=cfg.get("feedback", "reasons"), seed=s.params["seed"])
    out = s.artifacts_dir / "metrics"
    out.mkdir(exist_ok=True)
    (out / "redteam.json").write_text(json.dumps(res["metrics"], indent=2))
    (out / "redteam_episodes.jsonl").write_text("".join(json.dumps(e) + "\n" for e in res["episodes"]))
    with tracking.run("redteam", f"redteam-{s.profile}", {"max_tries": cfg.get("max_tries", 5),
                                                         "feedback": cfg.get("feedback", "reasons")}):
        tracking.log_metrics({k: v for k, v in res["metrics"].items() if isinstance(v, (int, float))})
        tracking.log_artifact(str(out / "redteam.json"))
    m = res["metrics"]
    print(f"[redteam] {m['n']} seeds: attack success {m['attack_success_rate']}, "
          f"mean tries to success {m['mean_tries_to_success']}, attacker policy {m['attacker_policy']}")


def stage_trust() -> None:
    """DVC stage `trust` = screen -> verify (agent) -> calibrate; owns cards, ocr, traces, aggregator."""
    _require_model_servers()   # before ~40 min of screening, not after
    agg = _s().artifacts_dir / "aggregator.json"
    if agg.exists():
        agg.unlink()
    stage_screen()
    stage_verify()
    stage_calibrate()


STAGES = {"trust": stage_trust, "sample": stage_sample, "poison": stage_poison, "embed": stage_embed, "screen": stage_screen,
          "verify": stage_verify, "calibrate": stage_calibrate, "index": stage_index, "queries": stage_queries,
          "evaluate": stage_evaluate, "judge": stage_judge, "redteam": stage_redteam}
ORDER = ["sample", "poison", "embed", "screen", "verify", "calibrate", "index", "queries", "evaluate"]


def main(argv: list[str] | None = None) -> None:
    argv = argv if argv is not None else sys.argv[1:]
    names = ORDER if not argv or argv == ["all"] else argv
    for n in names:
        STAGES[n]()


if __name__ == "__main__":
    main()
