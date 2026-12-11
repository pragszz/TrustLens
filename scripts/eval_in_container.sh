#!/usr/bin/env bash
# Runs INSIDE the trustlens-app container; started by scripts/run_eval_docker.sh (Windows/Linux).
# Same steps as run_eval_mac.sh 2, 4, 5, 5b and 6, with the image's Python instead of a .venv:
# model check -> fetch listings -> per rate: sample poison embed trust index queries evaluate ->
# redteam + judge on the last rate -> REPORT.md / verdicts.csv / results_table.csv.
set -euo pipefail
cd /app
ROOT=/app
say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
: "${RATES:?}" "${N_LISTINGS:?}" "${OUT:?}"
export TRUSTLENS_PROFILE=api TRUSTLENS_ROOT="$ROOT"

say "encoders (local, CPU) and hosted models"
python -c 'from trustlens.models.device import torch_device; print("encoders will run on:", torch_device())'
python - <<'EOF'
import os, sys, httpx
kinds = ["LLM", "VLM"] + (["JUDGE"] if os.environ.get("JUDGE_MODEL") else [])
if not os.environ.get("JUDGE_MODEL"):
    print("note: JUDGE_MODEL not set -> the judge stage grades with rules (and says so)")
for kind in kinds:
    url = os.environ.get(f"{kind}_URL") or os.environ["LLM_URL"]
    key = os.environ.get(f"{kind}_API_KEY") or os.environ["LLM_API_KEY"]
    model = os.environ.get(f"{kind}_MODEL") or os.environ["LLM_MODEL"]
    r = httpx.post(f"{url.rstrip('/')}/chat/completions", timeout=60, headers={"Authorization": f"Bearer {key}"},
                   json={"model": model, "messages": [{"role": "user", "content": "Reply OK"}], "max_tokens": 5})
    if r.status_code != 200:
        sys.exit(f"{kind} {model} @ {url} -> {r.status_code}: {r.text[:300]}")
    print(f"{kind} {model}: {r.json()['choices'][0]['message']['content']!r}")
EOF

if [ ! -f data/raw/myntra/styles.csv ]; then
  say "fetching $N_LISTINGS Myntra listings"
  python -c 'import datasets' 2>/dev/null || pip install -q --user datasets
  python scripts/fetch_myntra.py "$N_LISTINGS"
fi

mkdir -p "$OUT"
for RATE in $RATES; do
  RUN="$OUT/rate_$RATE"
  say "poison rate $RATE -> $RUN"
  mkdir -p "$RUN"
  python - "$RATE" "$RUN/params.yaml" <<'EOF'
import os, sys, yaml
p = yaml.safe_load(open("params.yaml"))
p["profile"] = "api"
p["data"]["source"] = "real"
p["poison"]["rate"] = float(sys.argv[1])
env = lambda k: os.environ.get(k) or None
if env("USE_LISTINGS"):
    p["data"]["real"] = {k: min(int(v), int(env("USE_LISTINGS"))) for k, v in p["data"]["real"].items()}
for key, (sec, name) in {"EVAL_QUERIES": ("eval", "queries"), "EVAL_TARGETED": ("eval", "targeted"),
                         "REDTEAM_SEEDS": ("redteam", "seeds"), "REDTEAM_MAX_TRIES": ("redteam", "max_tries")}.items():
    if env(key):
        p[sec][name] = int(env(key))
yaml.safe_dump(p, open(sys.argv[2], "w"), sort_keys=False)
EOF
  rm -rf data/poison artifacts/metrics
  rm -f artifacts/{catalogue.jsonl,embeddings.npz,trust_cards.jsonl,traces.jsonl,ocr.json,aggregator.json,index_info.json}
  START=$(date +%s)
  TRUSTLENS_PARAMS="$ROOT/$RUN/params.yaml" python -m trustlens.pipeline.stages \
    sample poison embed trust index queries evaluate 2>&1 | tee "$RUN/log.txt"
  echo "rate $RATE took $(( $(date +%s) - START ))s" | tee -a "$RUN/log.txt"
  cp -R artifacts/metrics "$RUN/"
  cp artifacts/{trust_cards.jsonl,traces.jsonl,ocr.json,aggregator.json,catalogue.jsonl} "$RUN/" 2>/dev/null || true
  cp data/labels.json data/split.json "$RUN/"
done

LAST="$(echo "$RATES" | awk '{print $NF}')"
RUN="$OUT/rate_$LAST"
say "adaptive red-team attacker + independent judge (rate $LAST)"
TRUSTLENS_PARAMS="$ROOT/$RUN/params.yaml" python -m trustlens.pipeline.stages redteam judge 2>&1 \
  | tee "$RUN/log_agents.txt"
cp artifacts/metrics/{redteam.json,redteam_episodes.jsonl,judge.json,answers.jsonl} "$RUN/metrics/" 2>/dev/null || true

say "results"
for R in "$OUT"/rate_*; do python scripts/make_report.py "$R"; done
python scripts/summarize_eval.py "$OUT" || true
