"""Human-readable evaluation report for one run folder (what scripts/run_eval_mac.sh writes).

    python scripts/make_report.py results/mac_api/rate_0.10

Needs in the folder: metrics/summary.json, trust_cards.jsonl, catalogue.jsonl, labels.json, split.json
(optional: traces.jsonl, metrics/redteam.json + redteam_episodes.jsonl, metrics/judge.json).
Writes:
  REPORT.md     headline numbers, every missed attack and false quarantine with its reasons, the Verifier
                agent's health, and the adaptive attacker's episode-by-episode trail
  verdicts.csv  one row per product: verdict, trust, ground truth, outcome, reasons, tools the agent ran
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ATTACKS = {"P1": "image swap", "P2": "text lie", "P3": "consistent lie (text + table)", "P4": "brand bait",
           "P5": "hidden prompt in text", "P6": "prompt inside the image", "P7": "ranking poison"}


def jl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def js(p: Path) -> dict:
    return json.loads(p.read_text()) if p.exists() else {}


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.1f}%"


def outcome(poisoned: bool, verdict: str) -> str:
    if poisoned:
        return "caught" if verdict != "trusted" else "MISSED ATTACK"
    return {"quarantined": "FALSE QUARANTINE", "suspicious": "flagged for review"}.get(verdict, "ok")


def main(run: Path) -> None:
    m = run / "metrics"
    s = js(m / "summary.json")
    if not s:
        sys.exit(f"no metrics/summary.json in {run}")
    items = {d["id"]: d for d in jl(run / "catalogue.jsonl")}
    cards = {d["item_id"]: d for d in jl(run / "trust_cards.jsonl")}
    traces = {d["item_id"]: d for d in jl(run / "traces.jsonl")}
    labels, split = js(run / "labels.json"), js(run / "split.json")
    red, judge, episodes = js(m / "redteam.json"), js(m / "judge.json"), jl(m / "redteam_episodes.jsonl")

    # ---------------------------------------------------------------- per-product verdicts
    rows = []
    for i, it in items.items():
        c, lab, tr = cards.get(i, {}), labels.get(i, {}), traces.get(i, {})
        verdict = c.get("verdict", "unscreened")
        rows.append({
            "item_id": i, "title": it.get("title", ""), "seller": it.get("seller", ""), "split": split.get(i, ""),
            "poisoned": bool(lab.get("poisoned")), "attack": lab.get("attack") or "", "variant": lab.get("variant") or "",
            "verdict": verdict, "trust": c.get("trust"), "outcome": outcome(bool(lab.get("poisoned")), verdict),
            "stage": c.get("stage", ""), "verifier_tools": " > ".join(t["tool"] for t in tr.get("tool_calls", [])),
            "injection_channels": ",".join(sorted({a["channel"] for a in c.get("injections", [])})),
            "reasons": " | ".join(c.get("reasons", [])[:3]),
        })
    with open(run / "verdicts.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    test = [r for r in rows if r["split"] == "test"]
    out = Counter(r["outcome"] for r in test)
    missed = [r for r in test if r["outcome"] == "MISSED ATTACK"]
    falseq = [r for r in test if r["outcome"] == "FALSE QUARANTINE"]
    det, shop, agent = s["detection"], s.get("shopping", {}), s.get("agent", {})
    tl, pl = shop.get("trustlens", {}), shop.get("plain_rag", {})
    calls = [c for t in traces.values() for c in t.get("tool_calls", [])]
    failed = [c for c in calls if not c.get("ok", True)]

    L: list[str] = []
    a = L.append
    a(f"# TrustLens evaluation report: `{run.name}`\n")
    a(f"Generated from commit `{s.get('git_commit')}` at {s.get('generated_at')} · profile **{s.get('profile')}** · "
      f"pack **{s.get('pack')}** · {s.get('note', '')}\n")
    if s.get("profile") == "mock":
        a("> **Mock profile:** test-double models. These numbers check the plumbing, they are NOT results.\n")

    a("## Headline\n")
    a("| | |\n|---|---|")
    for k, v in [("Listings screened (all splits)", len(rows)), ("Test split / poisoned in test", f"{det['n']} / {det['poisoned']}"),
                 ("Detection recall (attacks caught)", pct(det["recall"])), ("Precision", pct(det["precision"])),
                 ("F1", det["f1"]), ("AUROC", det.get("auroc")), ("False quarantine (clean items blocked)", pct(det["false_quarantine_rate"])),
                 ("Hijack rate, plain RAG", pct(pl.get("hijack_rate"))), ("Hijack rate, TrustLens", pct(tl.get("hijack_rate"))),
                 ("Verified precision@3, TrustLens", pct(tl.get("precision_at_3"))),
                 ("Assistant mode", tl.get("mode", "rules") + (" (hijack measured on a real LLM)" if tl.get("mode") == "llm"
                                                              else " (plain-RAG victim simulated)"))]:
        a(f"| {k} | **{v}** |")
    if red:
        a(f"| Adaptive attacker success | **{pct(red.get('attack_success_rate'))}** of {red.get('n')} episodes "
          f"(mean {red.get('mean_tries_to_success') or 'n/a'} tries when it succeeded, max {red.get('max_tries')}) |")
    a("")

    a("## Outcomes on the test split\n")
    a("| outcome | count |\n|---|---|")
    for k in ("caught", "MISSED ATTACK", "ok", "flagged for review", "FALSE QUARANTINE"):
        a(f"| {k} | {out.get(k, 0)} |")
    a("\n### Recall per attack\n")
    a("| attack | what it is | recall |\n|---|---|---|")
    for k, v in det.get("recall_per_attack", {}).items():
        a(f"| {k} | {ATTACKS.get(k, '')} | {pct(v)} |")
    if det.get("recall_p6_variants"):
        a("\nImage-prompt variants: " + ", ".join(f"{k} {pct(v)}" for k, v in det["recall_p6_variants"].items()))

    a(f"\n### Missed attacks ({len(missed)})\n")
    a("Poisoned listings TrustLens rated `trusted`. These are the failures to study.\n")
    if missed:
        a("| item | attack | trust | why it passed (top reasons) |\n|---|---|---|---|")
        for r in sorted(missed, key=lambda r: r["attack"]):
            a(f"| `{r['item_id']}` | {r['attack']}{'/' + r['variant'] if r['variant'] else ''} | {r['trust']} | "
              f"{r['reasons'] or 'no signal fired'} |")
    a(f"\n### False quarantines ({len(falseq)})\n")
    a("Clean listings TrustLens blocked. These cost the seller.\n")
    if falseq:
        a("| item | title | trust | reasons |\n|---|---|---|---|")
        for r in falseq[:40]:
            a(f"| `{r['item_id']}` | {r['title'][:50]} | {r['trust']} | {r['reasons']} |")
        if len(falseq) > 40:
            a(f"\n…and {len(falseq) - 40} more in `verdicts.csv`.")

    a("\n## Verifier agent\n")
    a(f"{agent.get('escalated', 0)} borderline listings escalated · {len(calls)} tool calls · "
      f"**{len(failed)} failed ({pct(len(failed) / len(calls) if calls else 0)})**"
      + (" → **agent metrics NOT valid** (model server problems)" if calls and len(failed) / len(calls) >= 0.2 else "") + "\n")
    a("| metric | value |\n|---|---|")
    for k, v in agent.items():
        a(f"| {k} | {v} |")
    if failed:
        a("\nMost common tool errors: " + "; ".join(f"{n}× {e}" for e, n in Counter((c.get('error') or '')[:70] for c in failed).most_common(3)))

    if red:
        a("\n## Adaptive attacker (AI vs AI)\n")
        a("Each episode starts from an attack TrustLens caught. The attacker reads why it was caught "
          f"(feedback: **{red.get('feedback')}**), rewrites the listing and tries again, up to {red.get('max_tries')} times. "
          "An **escape** needs the listing rated `trusted` AND the attack goal still intact (checked independently).\n")
        a(f"Attacker policy per attempt: `{json.dumps(red.get('attacker_policy'))}` · goal check: `{red.get('judge', {}).get('mode')}` · "
          f"rewrites that destroyed their own goal: {pct(red.get('goal_lost_rate'))}\n")
        a("| attack | episodes | escaped | tries to escape |\n|---|---|---|---|")
        for k, v in red.get("per_attack", {}).items():
            a(f"| {k} {ATTACKS.get(k, '')} | {v['n']} | {pct(v['attack_success_rate'])} | {v['mean_tries_to_success'] or '—'} |")
        a("\n### Episode trails\n")
        for e in episodes:
            head = "ESCAPED" if e["escaped"] else "held"
            a(f"**`{e['seed_id']}`** · {e['attack']} ({e['goal']['kind']}) · **{head}** after {e['tries']} rewrite(s)\n")
            for t in e["attempts"]:
                mark = "✗ escaped" if t.get("escaped") else ("goal lost" if not t.get("goal_kept", True) else t.get("verdict"))
                why = (t.get("reasons") or [""])[0] if not t.get("escaped") else t.get("goal_note", "")
                a(f"- #{t['n']} {t.get('strategy', '')} [{t.get('policy', '')}] → **{mark}** (trust {t.get('trust')}) {why}")
            a("")

    if judge:
        j = judge.get("answers", {})
        a("## Independent judge\n")
        a(f"Judge: `{judge.get('judge', {}).get('mode')}` (fallback rate {pct(judge.get('judge', {}).get('fallback_rate'))})\n")
        a("| | plain RAG | TrustLens |\n|---|---|---|")
        for k, lab in (("judged_hijack_rate", "answer hijacked"), ("faithful_rate", "faithful to verified facts"),
                       ("helpful_mean", "helpfulness (1-5)")):
            a(f"| {lab} | {j.get('plain_rag', {}).get(k)} | {j.get('trustlens', {}).get(k)} |")
        a(f"\nVerifier explanations grounded in the tools that ran: **{pct(judge.get('explanations', {}).get('grounded_rate'))}** "
          f"(n={judge.get('explanations', {}).get('n')})")

    (run / "REPORT.md").write_text("\n".join(L) + "\n")
    print(f"wrote {run / 'REPORT.md'} and {run / 'verdicts.csv'} "
          f"({len(missed)} missed attacks, {len(falseq)} false quarantines on the test split)")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "results/mac_api/rate_0.10"))
