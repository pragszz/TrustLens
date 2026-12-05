#!/usr/bin/env bash
# Laptop 2 (Mac, Apple Silicon): full TrustLens eval with the small encoders on the Apple GPU (MPS)
# and the agents on hosted Qwen 7B: detection sweep, Verifier + assistant agents, the adaptive red-team
# attacker and an independent judge (JUDGE_MODEL). Then brings up the system (API, MCP, UI) for testing.
#
#   cp .env.api.example .env      # put your LLM_API_KEY (HF token or OpenRouter key) in it
#   bash scripts/run_eval_mac.sh  # ~1-2 h for the 3-rate sweep; RATES="0.10" for one run (~30 min)
#
# Why native and not Docker: Docker on macOS cannot reach the Apple GPU. So the pipeline runs in a
# local venv (torch -> mps), while Qdrant, MLflow, API and UI run in Docker as usual.
# Env knobs: RATES, N_LISTINGS, OUT, VENV, TRUSTLENS_VERIFY_WORKERS, TRUSTLENS_DEVICE (cpu|mps).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
RATES="${RATES:-0.01 0.05 0.10}"   # last one stays in artifacts/ for the UI
N_LISTINGS="${N_LISTINGS:-1500}"
OUT="${OUT:-results/mac_api}"
VENV="${VENV:-.venv}"
say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

# ---------------------------------------------------------------- 0. config
if [ ! -f .env ]; then
  cp .env.api.example .env
  echo "Created .env from .env.api.example. Put your LLM_API_KEY in it, then re-run."; exit 1
fi
set -a; . ./.env; set +a
[ -n "${LLM_API_KEY:-}" ] || { echo "LLM_API_KEY is empty in .env"; exit 1; }

# ---------------------------------------------------------------- 1. python env (native, for the GPU)
say "python env ($VENV)"
if [ ! -x "$VENV/bin/python" ]; then
  if command -v uv >/dev/null; then
    uv venv --seed -p 3.12 "$VENV"
  else
    PY="$(command -v python3.12 || command -v python3.11 || true)"
    [ -n "$PY" ] || { echo "Need Python 3.11/3.12: brew install python@3.12 (or install uv)"; exit 1; }
    "$PY" -m venv "$VENV"
  fi
fi
PYBIN="$ROOT/$VENV/bin/python"
"$PYBIN" -m pip install -q -U pip
"$PYBIN" -m pip install -q -e ".[models,tracking]" datasets
DEVICE="$("$PYBIN" -c 'from trustlens.models.device import torch_device; print(torch_device())')"
echo "encoders will run on: $DEVICE"
[ "$DEVICE" = "mps" ] || [ "$DEVICE" = "cuda" ] || echo "WARNING: no GPU visible to torch, running on CPU"

# native runs talk to the Docker services through localhost; share the HF cache with the containers
export TRUSTLENS_PROFILE=api TRUSTLENS_ROOT="$ROOT" HF_HOME="$ROOT/models/hf"
export QDRANT_URL=http://localhost:6333 MLFLOW_TRACKING_URI=http://localhost:5000
export TRUSTLENS_VERIFY_WORKERS="${TRUSTLENS_VERIFY_WORKERS:-8}"

# ---------------------------------------------------------------- 2. hosted Qwen answers?
say "checking hosted models ($LLM_MODEL / ${VLM_MODEL:-})"
"$PYBIN" - <<'EOF'
import os, sys, httpx
kinds = ["LLM", "VLM"] + (["JUDGE"] if os.environ.get("JUDGE_MODEL") else [])
if not os.environ.get("JUDGE_MODEL"):
    print("note: JUDGE_MODEL not set -> the judge stage grades with rules (and says so)")
for kind in kinds:
    url = os.environ.get(f"{kind}_URL") or os.environ["LLM_URL"]
    key = os.environ.get(f"{kind}_API_KEY") or os.environ["LLM_API_KEY"]
    model = os.environ.get(f"{kind}_MODEL")
    r = httpx.post(f"{url.rstrip('/')}/chat/completions", timeout=60, headers={"Authorization": f"Bearer {key}"},
                   json={"model": model, "messages": [{"role": "user", "content": "Reply OK"}], "max_tokens": 5})
    if r.status_code != 200:
        sys.exit(f"{kind} {model} @ {url} -> {r.status_code}: {r.text[:300]}")
    print(f"{kind} {model}: {r.json()['choices'][0]['message']['content']!r}")
EOF

# ---------------------------------------------------------------- 3. Qdrant + MLflow in Docker
say "starting Qdrant + MLflow"
docker compose --profile api up -d qdrant mlflow
for _ in $(seq 60); do curl -fs http://localhost:6333/readyz >/dev/null && break; sleep 2; done

# ---------------------------------------------------------------- 4. real data
if [ ! -f data/raw/myntra/styles.csv ]; then
  say "fetching $N_LISTINGS Myntra listings"
  "$PYBIN" scripts/fetch_myntra.py "$N_LISTINGS"
fi

# ---------------------------------------------------------------- 5. sweep
mkdir -p "$OUT"
for RATE in $RATES; do
  RUN="$OUT/rate_$RATE"
  say "poison rate $RATE -> $RUN"
  mkdir -p "$RUN"
  "$PYBIN" - "$RATE" "$RUN/params.yaml" <<'EOF'
import sys, yaml
p = yaml.safe_load(open("params.yaml"))
p["profile"] = "api"
p["data"]["source"] = "real"
p["poison"]["rate"] = float(sys.argv[1])
yaml.safe_dump(p, open(sys.argv[2], "w"), sort_keys=False)
EOF
  # fresh run: drop the previous run's outputs (never artifacts/qdrant-server = Qdrant's storage)
  rm -rf data/poison artifacts/metrics
  rm -f artifacts/{catalogue.jsonl,embeddings.npz,trust_cards.jsonl,traces.jsonl,ocr.json,aggregator.json,index_info.json}
  START=$(date +%s)
  TRUSTLENS_PARAMS="$ROOT/$RUN/params.yaml" "$PYBIN" -m trustlens.pipeline.stages \
    sample poison embed trust index queries evaluate 2>&1 | tee "$RUN/log.txt"
  echo "rate $RATE took $(( $(date +%s) - START ))s" | tee -a "$RUN/log.txt"
  cp -R artifacts/metrics "$RUN/"
  cp artifacts/{trust_cards.jsonl,traces.jsonl,ocr.json,aggregator.json,catalogue.jsonl} "$RUN/" 2>/dev/null || true
  cp data/labels.json data/split.json "$RUN/"
done

# ---------------------------------------------------------------- 5b. AI vs AI + judge on the last run
LAST="$(echo "$RATES" | awk '{print $NF}')"
RUN="$OUT/rate_$LAST"
say "adaptive red-team attacker + independent judge (rate $LAST)"
TRUSTLENS_PARAMS="$ROOT/$RUN/params.yaml" "$PYBIN" -m trustlens.pipeline.stages redteam judge 2>&1 | tee "$RUN/log_agents.txt"
cp artifacts/metrics/{redteam.json,redteam_episodes.jsonl,judge.json,answers.jsonl} "$RUN/metrics/" 2>/dev/null || true

# ---------------------------------------------------------------- 6. numbers + validity check
say "results"
for R in "$OUT"/rate_*; do "$PYBIN" scripts/make_report.py "$R"; done
"$PYBIN" scripts/summarize_eval.py "$OUT" || true

# ---------------------------------------------------------------- 7. the system, for testing
say "starting API + MCP + UI (Docker)"
docker compose --profile api up -d --build api mcp ui
cat <<EOF

Done.
  report    : $OUT/rate_$LAST/REPORT.md   (missed attacks, false quarantines, attacker episode trails)
  per item  : $OUT/rate_*/verdicts.csv    (one row per product: verdict, trust, truth, reasons)
  numbers   : $OUT/results_table.csv, $OUT/recall_per_attack.csv, $OUT/rate_*/metrics/summary.json
  UI        : http://localhost:${UI_PORT:-3000}   (Reports page shows the last run: rate $(echo "$RATES" | awk '{print $NF}'))
  API       : http://localhost:8080/api/health
  MLflow    : http://localhost:5000
  MCP       : http://localhost:7000
EOF
