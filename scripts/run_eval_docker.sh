#!/usr/bin/env bash
# Windows (Git Bash) / Linux: the same eval as run_eval_mac.sh, but the pipeline runs inside the app
# container, so nothing is installed on the host except Docker. The agents (LLM, VLM, judge) are hosted
# APIs from .env; the four small encoders (Marqo, Prompt Guard / ProtectAI, NLI, RapidOCR) download once
# into ./models/hf (~1.5 GB) and run on CPU in the container.
#
#   DEMO=1 bash scripts/run_eval_docker.sh     # few examples: 5 listings (+attacked copies), 3 red-team
#                                              # episodes x 3 tries, 4 queries -> results/docker_demo
#   N_LISTINGS=30 DEMO=1 bash scripts/run_eval_docker.sh   # a little bigger, still cheap
#   RATES="0.10" bash scripts/run_eval_docker.sh            # one real run -> results/docker_api
# Same knobs as run_eval_mac.sh: RATES, N_LISTINGS, OUT, EVAL_QUERIES, EVAL_TARGETED, REDTEAM_SEEDS,
# REDTEAM_MAX_TRIES, TRUSTLENS_VERIFY_WORKERS. REBUILD=1 forces an image rebuild. NO_UI=1 skips step 4.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1            # Git Bash: don't rewrite /app paths given to docker
if [ "${DEMO:-0}" = "1" ]; then
  : "${RATES:=0.10}" "${N_LISTINGS:=5}" "${OUT:=results/docker_demo}"
  : "${EVAL_QUERIES:=4}" "${EVAL_TARGETED:=3}" "${REDTEAM_SEEDS:=3}" "${REDTEAM_MAX_TRIES:=3}"
fi
USE_LISTINGS="${N_LISTINGS:-}"
RATES="${RATES:-0.01 0.05 0.10}"
N_LISTINGS="${N_LISTINGS:-1500}"
OUT="${OUT:-results/docker_api}"
say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
dc() { docker compose --profile api --profile jobs "$@"; }

# ---------------------------------------------------------------- 0. config (never prints the key)
[ -f .env ] || { cp .env.api.example .env; echo "Created .env: put your LLM_API_KEY in it, then re-run."; exit 1; }
KEY="$(grep -E '^LLM_API_KEY=' .env | tail -1 | cut -d= -f2- | tr -d '\r" ')"
[ -n "$KEY" ] || { echo "LLM_API_KEY is empty in .env"; exit 1; }
case "$KEY" in *xxx*|*your*|*"<"*) echo "LLM_API_KEY in .env is still a placeholder"; exit 1;; esac
unset KEY

# ---------------------------------------------------------------- 1. app image with the encoder libraries
IMAGE="$(dc config --images pipeline | head -1)"
if [ "${REBUILD:-0}" = "1" ] || ! docker run --rm "$IMAGE" python -c "import torch" >/dev/null 2>&1; then
  say "building $IMAGE (CPU torch + encoders' libraries, one time, ~10 min)"
  dc build pipeline
fi
mkdir -p models/hf

# ---------------------------------------------------------------- 2. Qdrant + MLflow
say "starting Qdrant + MLflow"
dc up -d qdrant mlflow
for _ in $(seq 60); do curl -fs http://localhost:6333/readyz >/dev/null && break; sleep 2; done

# ---------------------------------------------------------------- 3. pipeline in the container
say "pipeline (in Docker) -> $OUT"
dc run --rm -T \
  -e RATES="$RATES" -e N_LISTINGS="$N_LISTINGS" -e OUT="$OUT" -e USE_LISTINGS="$USE_LISTINGS" \
  -e EVAL_QUERIES="${EVAL_QUERIES:-}" -e EVAL_TARGETED="${EVAL_TARGETED:-}" \
  -e REDTEAM_SEEDS="${REDTEAM_SEEDS:-}" -e REDTEAM_MAX_TRIES="${REDTEAM_MAX_TRIES:-}" \
  -e TRUSTLENS_VERIFY_WORKERS="${TRUSTLENS_VERIFY_WORKERS:-8}" \
  pipeline "bash scripts/eval_in_container.sh"

# ---------------------------------------------------------------- 4. the system, for testing
LAST="$(echo "$RATES" | awk '{print $NF}')"
if [ "${NO_UI:-0}" != "1" ]; then
  say "starting API + MCP + UI (Docker)"
  dc build ui                       # always: the UI image is small, and a stale one hides frontend changes
  dc up -d api mcp ui
fi
cat <<EOF

Done.
  report    : $OUT/rate_$LAST/REPORT.md   (missed attacks, false quarantines, attacker episode trails)
  per item  : $OUT/rate_*/verdicts.csv    (one row per item: verdict, trust, truth, reasons)
  numbers   : $OUT/results_table.csv, $OUT/rate_*/metrics/summary.json
  UI        : http://localhost:${UI_PORT:-3000}
  API       : http://localhost:8080/api/health
  MLflow    : http://localhost:5000
  MCP       : http://localhost:7000/mcp
EOF
