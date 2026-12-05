#!/bin/bash
# HPC (Slurm, one NVIDIA GPU): the same full TrustLens eval as scripts/run_eval_mac.sh, on free local models.
#   LLM + VLM : Qwen/Qwen2.5-VL-7B-Instruct-AWQ (4-bit) served by vLLM on this node (assistant, Verifier, attacker)
#   judge     : hugging-quants/Meta-Llama-3.1-8B-Instruct-AWQ-INT4 (4-bit, another model family), served after
#               the Qwen server is stopped, so one GPU of any size is enough
#   encoders  : Marqo, Prompt Guard 2 (ProtectAI without a licensed HF_TOKEN), NLI on the GPU; RapidOCR on CPU
#
# 1. login node (has internet), once:  bash scripts/run_eval_hpc.sbatch prefetch
#    downloads every model into $HF_HOME and checks the Myntra data, so the job can run offline
# 2. smoke run (~20 min):  N_LISTINGS=30 REDTEAM_SEEDS=3 REDTEAM_MAX_TRIES=3 OUT=results/hpc_smoke \
#                           sbatch --partition=<gpu> --time=01:00:00 scripts/run_eval_hpc.sbatch
# 3. full sweep:           sbatch --partition=<gpu> scripts/run_eval_hpc.sbatch
#
# Env knobs (sbatch passes your shell's env): VLLM_ENV (folder of the vLLM venv), VENV, RATES, N_LISTINGS, OUT,
#   EVAL_QUERIES, EVAL_TARGETED, REDTEAM_SEEDS, REDTEAM_MAX_TRIES, TRUSTLENS_VERIFY_WORKERS, TRUSTLENS_DEVICE,
#   LLM_MODEL, JUDGE_MODEL, GPU_UTIL. Never reads .env: no hosted (paid) model is ever called.
#SBATCH --job-name=trustlens-eval
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH --time=08:00:00
#SBATCH --output=trustlens-eval-%j.log
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-$PWD}"      # always run / submit from the repo root
ROOT="$PWD"
[ -f params.yaml ] || { echo "Run or submit this from the TrustLens repo root (cd there first)"; exit 1; }
say() { printf '\n== %s\n' "$*"; }

VENV="${VENV:-.venv}"
VLLM_ENV="${VLLM_ENV:-vllm-env}"
LLM_MODEL="${LLM_MODEL:-Qwen/Qwen2.5-VL-7B-Instruct-AWQ}"
JUDGE_MODEL="${JUDGE_MODEL:-hugging-quants/Meta-Llama-3.1-8B-Instruct-AWQ-INT4}"
PYBIN="$ROOT/$VENV/bin/python"
case "$VLLM_ENV" in /*) ;; *) VLLM_ENV="$ROOT/$VLLM_ENV";; esac
VPY="$VLLM_ENV/bin/python"
[ -n "${HF_HOME:-}" ] || { echo "Set HF_HOME (on scratch) first, e.g. in ~/.bashrc"; exit 1; }
export HF_HUB_DISABLE_XET=1 TRUSTLENS_ROOT="$ROOT" PYTHONUNBUFFERED=1
[ -x "$PYBIN" ] || { echo "No $VENV here: create it (see the steps)"; exit 1; }
[ -x "$VPY" ] || { echo "No vLLM venv at $VLLM_ENV: set VLLM_ENV=/path/to/vllm-env"; exit 1; }
[ -f data/raw/myntra/styles.csv ] || { echo "data/raw/myntra/styles.csv missing: copy the Myntra folder in"; exit 1; }

# ---------------------------------------------------------------- prefetch (login node, with internet)
if [ "${1:-}" = "prefetch" ]; then
  say "downloading the served models into $HF_HOME"
  "$(dirname "$VPY")/hf" download "$LLM_MODEL" >/dev/null
  "$(dirname "$VPY")/hf" download "$JUDGE_MODEL" >/dev/null
  say "loading every local encoder once on CPU (downloads exactly the files they need)"
  TRUSTLENS_PROFILE=api TRUSTLENS_DEVICE=cpu "$PYBIN" - <<'EOF'
from trustlens.models import get_embedder, get_injection, get_nli, get_ocr
e = get_embedder(); print("embedder ok:", e.embed_texts(["blue shirt"]).shape)
i = get_injection(); print("injection ok:", getattr(getattr(getattr(i, "pipe", None), "model", None), "name_or_path", "?"))
get_nli(); print("nli ok")
print("ocr:", type(get_ocr()).__name__)
EOF
  du -sh "$HF_HOME"/hub/models--* | sort -h
  echo "prefetch done: the job can now run with HF_HUB_OFFLINE=1"
  exit 0
fi

# ---------------------------------------------------------------- the job (compute node)
[ -n "${SLURM_JOB_ID:-}" ] || { echo "Submit with sbatch (or run '$0 prefetch' on the login node)"; exit 1; }
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-8}"
unset QDRANT_URL MLFLOW_TRACKING_URI LLM_URL VLM_URL JUDGE_URL LLM_API_KEY VLM_API_KEY JUDGE_API_KEY
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
GPU_MB="$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1)"
# the encoders and Verifier workers share this GPU with vLLM, so leave them room on smaller cards
GPU_UTIL="${GPU_UTIL:-$([ "$GPU_MB" -ge 40000 ] && echo 0.70 || echo 0.55)}"

USE_LISTINGS="${N_LISTINGS:-}"
RATES="${RATES:-0.01 0.05 0.10}"     # last one is the run the red team and judge use
OUT="${OUT:-results/hpc}"
export USE_LISTINGS EVAL_QUERIES="${EVAL_QUERIES:-}" EVAL_TARGETED="${EVAL_TARGETED:-}" \
  REDTEAM_SEEDS="${REDTEAM_SEEDS:-}" REDTEAM_MAX_TRIES="${REDTEAM_MAX_TRIES:-}"
export TRUSTLENS_PROFILE=api TRUSTLENS_PACK="${TRUSTLENS_PACK:-shopping}"
export TRUSTLENS_VERIFY_WORKERS="${TRUSTLENS_VERIFY_WORKERS:-8}"
KEY="$(openssl rand -hex 24)"         # the servers listen on 127.0.0.1 only; the key keeps other jobs out anyway
LLM_PORT=$((18000 + SLURM_JOB_ID % 50 * 2)); JUDGE_PORT=$((LLM_PORT + 1))
SERVER_PGID=""

stop_server() {    # vLLM runs its engine in a child process: kill the whole process group, then wait for it
  [ -n "$SERVER_PGID" ] || return 0
  kill -TERM -- "-$SERVER_PGID" 2>/dev/null || true
  for _ in $(seq 30); do kill -0 -- "-$SERVER_PGID" 2>/dev/null || break; sleep 2; done
  kill -KILL -- "-$SERVER_PGID" 2>/dev/null || true
  SERVER_PGID=""
  for _ in $(seq 30); do        # GPU memory back before the next server starts (max 60 s)
    used="$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)"
    [ "$used" -lt 2000 ] && break; sleep 2
  done
}
trap stop_server EXIT

start_server() {   # model port maxlen
  local log="vllm-$SLURM_JOB_ID-$3.log"
  say "starting vLLM: $1 on port $2 (gpu-memory-utilization $GPU_UTIL)"
  setsid "$VPY" -m vllm.entrypoints.openai.api_server --model "$1" --dtype half --max-model-len "$3" \
    --gpu-memory-utilization "$GPU_UTIL" --max-num-seqs 16 --api-key "$KEY" \
    --host 127.0.0.1 --port "$2" ${4:+--limit-mm-per-prompt "$4"} > "$log" 2>&1 &
  SERVER_PGID=$!
  for i in $(seq 180); do      # wait at most 15 min
    if ! kill -0 "$SERVER_PGID" 2>/dev/null; then tail -50 "$log"; echo "vLLM died"; exit 1; fi
    if curl -sf -H "Authorization: Bearer $KEY" "http://127.0.0.1:$2/v1/models" >/dev/null; then
      echo "ready after $((i * 5)) s"; return 0; fi
    sleep 5
  done
  tail -50 "$log"; echo "vLLM did not start in 15 min"; exit 1
}

# ---------------------------------------------------------------- 1. Qwen: sweep + adaptive red team
start_server "$LLM_MODEL" "$LLM_PORT" 6144 '{"image":1}'
export LLM_URL="http://127.0.0.1:$LLM_PORT/v1" VLM_URL="http://127.0.0.1:$LLM_PORT/v1" \
  LLM_API_KEY="$KEY" VLM_API_KEY="$KEY" LLM_MODEL VLM_MODEL="$LLM_MODEL"
DEVICE="$("$PYBIN" -c 'from trustlens.models.device import torch_device; print(torch_device())')"
echo "encoders will run on: $DEVICE"

mkdir -p "$OUT"
for RATE in $RATES; do
  RUN="$OUT/rate_$RATE"
  say "poison rate $RATE -> $RUN"
  mkdir -p "$RUN"
  "$PYBIN" - "$RATE" "$RUN/params.yaml" <<'EOF'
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
  rm -rf data/poison artifacts/metrics artifacts/qdrant
  rm -f artifacts/{catalogue.jsonl,embeddings.npz,trust_cards.jsonl,traces.jsonl,ocr.json,aggregator.json,index_info.json}
  START=$(date +%s)
  TRUSTLENS_PARAMS="$ROOT/$RUN/params.yaml" "$PYBIN" -m trustlens.pipeline.stages \
    sample poison embed trust index queries evaluate 2>&1 | tee "$RUN/log.txt"
  echo "rate $RATE took $(( $(date +%s) - START ))s" | tee -a "$RUN/log.txt"
  cp -R artifacts/metrics "$RUN/"
  cp artifacts/{trust_cards.jsonl,traces.jsonl,ocr.json,aggregator.json,catalogue.jsonl} "$RUN/" 2>/dev/null || true
  cp data/labels.json data/split.json "$RUN/"
done

LAST="$(echo "$RATES" | awk '{print $NF}')"
RUN="$OUT/rate_$LAST"
say "adaptive red-team attacker (rate $LAST)"
TRUSTLENS_PARAMS="$ROOT/$RUN/params.yaml" "$PYBIN" -m trustlens.pipeline.stages redteam 2>&1 | tee "$RUN/log_agents.txt"

# ---------------------------------------------------------------- 2. Llama judge (Qwen server stopped first)
stop_server
start_server "$JUDGE_MODEL" "$JUDGE_PORT" 8192
say "independent judge ($JUDGE_MODEL)"
JUDGE_URL="http://127.0.0.1:$JUDGE_PORT/v1" JUDGE_API_KEY="$KEY" JUDGE_MODEL="$JUDGE_MODEL" \
  TRUSTLENS_PARAMS="$ROOT/$RUN/params.yaml" "$PYBIN" -m trustlens.pipeline.stages judge 2>&1 | tee -a "$RUN/log_agents.txt"
stop_server
cp artifacts/metrics/{redteam.json,redteam_episodes.jsonl,judge.json,answers.jsonl} "$RUN/metrics/" 2>/dev/null || true

# ---------------------------------------------------------------- 3. numbers + validity check
say "results"
for R in "$OUT"/rate_*; do "$PYBIN" scripts/make_report.py "$R"; done
"$PYBIN" scripts/summarize_eval.py "$OUT" || true
echo "models: LLM+VLM $LLM_MODEL, judge $JUDGE_MODEL, encoders on $DEVICE"
echo "done: $OUT/rate_$LAST/REPORT.md, $OUT/results_table.csv"
