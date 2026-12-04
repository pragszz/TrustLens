#!/usr/bin/env bash
# Downloads the GGUF models for llama.cpp into ./models with stable names:
#   models/llm.gguf  models/vlm.gguf  models/vlm-mmproj.gguf  [models/judge.gguf]
# Usage: bash scripts/download_models.sh lite|standard [--judge]
# Needs: pip install -U "huggingface_hub[cli]"   (and `huggingface-cli login` for gated repos)
# Repo / file names change over time: if a pattern matches nothing, open the repo page and adjust.
set -euo pipefail
PROFILE="${1:-lite}"; JUDGE="${2:-}"
mkdir -p models && cd models
get() {  # repo  include-pattern  target-name
  local repo="$1" pat="$2" out="$3" tmp
  tmp="$(mktemp -d)"
  huggingface-cli download "$repo" --include "$pat" --local-dir "$tmp" >/dev/null
  local f; f="$(find "$tmp" -name '*.gguf' | head -n1)"
  [ -n "$f" ] || { echo "No file matching $pat in $repo — check the model page"; exit 1; }
  mv "$f" "$out"; rm -rf "$tmp"; echo "✓ $out  <- $repo/$(basename "$f")"
}
get Qwen/Qwen2.5-1.5B-Instruct-GGUF "*q4_k_m.gguf" llm.gguf
if [ "$PROFILE" = "standard" ]; then
  get ggml-org/Qwen2.5-VL-3B-Instruct-GGUF "*Q4_K_M.gguf" vlm.gguf
  get ggml-org/Qwen2.5-VL-3B-Instruct-GGUF "mmproj*" vlm-mmproj.gguf
else
  get ggml-org/SmolVLM-500M-Instruct-GGUF "*Q8_0.gguf" vlm.gguf
  get ggml-org/SmolVLM-500M-Instruct-GGUF "mmproj*" vlm-mmproj.gguf
fi
if [ "$JUDGE" = "--judge" ]; then
  get bartowski/Llama-3.2-3B-Instruct-GGUF "*Q4_K_M.gguf" judge.gguf
fi
echo "Encoders (Marqo, Prompt Guard, DeBERTa NLI, RapidOCR) download automatically on first use into models/hf."
