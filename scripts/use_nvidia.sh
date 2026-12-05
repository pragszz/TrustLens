#!/usr/bin/env bash
# Point TrustLens (API, MCP, UI) at NVIDIA's hosted models: build.nvidia.com, OpenAI-compatible, free developer key.
#   1. Add to .env (no quotes):   NVIDIA_API_KEY=nvapi-...
#   2. bash scripts/use_nvidia.sh            # picks a Qwen vision model if your key can use one,
#                                            # else google/gemma-3-12b-it (reads images, answers without thinking)
#      bash scripts/use_nvidia.sh <model>    # or name the model yourself (see the list it prints)
# It tests one text call and one real product-photo call, backs up .env to .env.before-nvidia.bak, rewrites
# the model lines (TRUSTLENS_PROFILE=api), restarts API + MCP and stops the local llama.cpp containers.
# Never prints the key. Undo:
#   cp .env.before-nvidia.bak .env && docker compose --profile lite up -d llm vlm && \
#   docker compose --profile lite up -d --force-recreate api mcp
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1            # Git Bash: don't rewrite container paths
URL=https://integrate.api.nvidia.com/v1
say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

KEY="$(grep -E '^NVIDIA_API_KEY=' .env 2>/dev/null | tail -1 | cut -d= -f2- | tr -d '\r" ' || true)"
[ -n "$KEY" ] || { echo "Add NVIDIA_API_KEY=nvapi-... to .env (key from build.nvidia.com), then re-run."; exit 1; }
IMAGE="$(docker compose config --images api | head -1)"
IMG="$(ls data/raw/myntra/images/*.jpg 2>/dev/null | head -1 || true)"

say "asking NVIDIA which models this key can use, then testing one"
export NV_KEY="$KEY"                 # passed by name (-e NV_KEY), so it never shows on a command line
MODEL="$(docker run --rm -i -e NV_KEY -e NV_URL="$URL" -e WANT="${1:-}" -e IMG="${IMG:+/$IMG}" \
  -v "$PWD/data:/data:ro" --entrypoint python "$IMAGE" - <<'EOF'
import base64, os, sys, httpx
url, H = os.environ["NV_URL"], {"Authorization": "Bearer " + os.environ["NV_KEY"]}
log = lambda *a: print(*a, file=sys.stderr)
r = httpx.get(url + "/models", headers=H, timeout=30)
if r.status_code != 200:
    sys.exit(f"model list -> {r.status_code}: {r.text[:300]}")
ids = sorted(m["id"] for m in r.json()["data"])
qwen = [i for i in ids if "qwen" in i.lower()]
qwen_vl = [i for i in qwen if any(s in i.lower() for s in ("-vl", "vl-", "omni"))]
log(f"{len(ids)} models for this key. Qwen: {qwen or 'none'}")
model = os.environ.get("WANT") or (qwen_vl[0] if qwen_vl else "google/gemma-3-12b-it")
if model not in ids:
    sys.exit(f"{model} is not available to this key. Available: {ids}")
if not qwen_vl and not os.environ.get("WANT"):
    log("no Qwen vision model on NVIDIA for this key -> using google/gemma-3-12b-it")

def chat(content, n):
    r = httpx.post(url + "/chat/completions", headers=H, timeout=120, json={
        "model": model, "temperature": 0, "max_tokens": n, "messages": [{"role": "user", "content": content}]})
    if r.status_code != 200:
        sys.exit(f"{model} -> {r.status_code}: {r.text[:300]}")
    return (r.json()["choices"][0]["message"].get("content") or "").strip()

log(f"text  ({model}):", repr(chat("Reply OK", 5)))
if os.environ.get("IMG"):
    b64 = base64.b64encode(open(os.environ["IMG"], "rb").read()).decode()
    reply = chat([{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                  {"type": "text", "text": 'Reply with JSON only: {"colour": "...", "category": "..."}'}], 80)
    log(f"image ({os.path.basename(os.environ['IMG'])}):", repr(reply))
    if "{" not in reply:
        log("WARNING: no JSON in the image reply (a thinking model, or too small): the image check would see "
            "'unknown'. Try another model: bash scripts/use_nvidia.sh <model>")
print(model)
EOF
)"
echo "using: $MODEL"

say "switching .env to NVIDIA (backup: .env.before-nvidia.bak)"
cp .env .env.before-nvidia.bak
NV_KEY="$KEY" NV_URL="$URL" NV_MODEL="$MODEL" awk '
  BEGIN { split("TRUSTLENS_PROFILE LLM_URL VLM_URL LLM_MODEL VLM_MODEL LLM_API_KEY", order, " ")
          v["TRUSTLENS_PROFILE"] = "api"; v["LLM_URL"] = ENVIRON["NV_URL"]; v["VLM_URL"] = ENVIRON["NV_URL"]
          v["LLM_MODEL"] = ENVIRON["NV_MODEL"]; v["VLM_MODEL"] = ENVIRON["NV_MODEL"]; v["LLM_API_KEY"] = ENVIRON["NV_KEY"] }
  { k = $0; sub(/=.*/, "", k); sub(/\r$/, "", k)
    if (k in v) { if (!(k in done)) { print k "=" v[k]; done[k] = 1 }; next }
    print }
  END { for (i = 1; i in order; i++) if (!(order[i] in done)) print order[i] "=" v[order[i]] }' \
  .env.before-nvidia.bak > .env
unset KEY
grep -E '^(TRUSTLENS_PROFILE|LLM_URL|VLM_URL|LLM_MODEL|VLM_MODEL)=' .env

say "restarting API + MCP on NVIDIA; stopping the local model containers"
docker compose --profile lite stop llm vlm 2>/dev/null || true
docker compose --profile api up -d --force-recreate api mcp
for _ in $(seq 40); do curl -fs -m 3 http://localhost:8080/api/health && break; sleep 3; done
echo
cat <<EOF

Done: TrustLens now uses $MODEL on NVIDIA for the LLM and the image checks.
  UI  http://localhost:3000 (Ctrl+F5)   API docs  http://localhost:8080/api/docs   MCP  http://localhost:7000/mcp
  Undo: cp .env.before-nvidia.bak .env  (then see the header of this script)
EOF
