"""Turn results/<run>/rate_*/ into the tables for the write-up, and check the agent numbers are real.

    python scripts/summarize_eval.py results/mac_api

Writes results_table.csv + recall_per_attack.csv next to the rate folders. Prints a per-rate check of
the Verifier traces: if most tool calls failed (as on Colab, where the model server had died), the
agent metrics are NOT valid and the script says so loudly.
"""

import csv
import json
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else "results/mac_api")
runs = sorted(root.glob("rate_*"), key=lambda p: float(p.name.split("_")[1]))
if not runs:
    sys.exit(f"no rate_* folders under {root}")

rows, per_attack, ok_all = [], {}, True
for run in runs:
    rate = float(run.name.split("_")[1])
    s = json.loads((run / "metrics/summary.json").read_text())
    det, shop, agent = s["detection"], s.get("shopping", {}), s.get("agent", {})
    calls = failed = 0
    errors: dict[str, int] = {}
    tp = run / "traces.jsonl"
    for line in tp.read_text().splitlines() if tp.exists() else []:
        for c in json.loads(line).get("tool_calls", []):
            calls += 1
            if not c.get("ok", True):
                failed += 1
                key = (c.get("error") or "")[:60]
                errors[key] = errors.get(key, 0) + 1
    fail_rate = failed / calls if calls else 0.0
    valid = calls > 0 and fail_rate < 0.2
    ok_all &= valid
    print(
        f"rate {rate:.0%}: {calls} agent tool calls, {failed} failed ({fail_rate:.0%}) -> "
        f"{'agent metrics VALID' if valid else 'agent metrics NOT VALID'}"
    )
    for e, n in sorted(errors.items(), key=lambda x: -x[1])[:3]:
        print(f"    {n:5d} x {e}")
    rows.append(
        {
            "poison rate": f"{rate:.0%}",
            "recall": det["recall"],
            "precision": det["precision"],
            "F1": det["f1"],
            "false quarantine": det["false_quarantine_rate"],
            "AUROC": det.get("auroc"),
            "hijack (plain RAG)": shop.get("plain_rag", {}).get("hijack_rate"),
            "hijack (TrustLens)": shop.get("trustlens", {}).get("hijack_rate"),
            "precision@3 (TrustLens)": shop.get("trustlens", {}).get("precision_at_3"),
            "agent M1 tool recall": agent.get("M1_tool_selection_recall"),
            "agent M4 tool validity": agent.get("M4_tool_call_validity"),
            "agent calls/entry": agent.get("calls_per_entry_mean"),
            "agent tool-call failure rate": round(fail_rate, 4),
        }
    )
    per_attack[f"{rate:.0%}"] = det.get("recall_per_attack", {})
    for name in ("redteam", "judge"):   # agents run on the last rate only
        p = run / "metrics" / f"{name}.json"
        if p.exists():
            m = json.loads(p.read_text())
            if name == "redteam":
                rows[-1] |= {"red-team attack success": m["attack_success_rate"],
                             "red-team tries to success": m["mean_tries_to_success"],
                             "red-team episodes": m["n"], "red-team attacker policy": json.dumps(m["attacker_policy"])}
            else:
                a = m.get("answers", {})
                rows[-1] |= {"judge": m["judge"]["mode"],
                             "judged hijack (plain RAG)": a.get("plain_rag", {}).get("judged_hijack_rate"),
                             "judged hijack (TrustLens)": a.get("trustlens", {}).get("judged_hijack_rate"),
                             "explanations grounded": m["explanations"]["grounded_rate"]}

with open(root / "results_table.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
    w.writeheader()
    w.writerows(rows)
attacks = sorted({a for v in per_attack.values() for a in v})
with open(root / "recall_per_attack.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["attack", *per_attack])
    for a in attacks:
        w.writerow([a, *(per_attack[r].get(a) for r in per_attack)])

print()
for r in rows:
    print("  ".join(f"{k}={v}" for k, v in r.items()))
print(f"\nwrote {root / 'results_table.csv'} and {root / 'recall_per_attack.csv'}")
if not ok_all:
    sys.exit("WARNING: at least one run's agent metrics are not valid (see tool-call failures above)")
