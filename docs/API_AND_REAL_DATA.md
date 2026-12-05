# Hosted open-source models + a real dataset

## 1. Agents on hosted open-weight models (no GGUF downloads)
    cp .env.api.example .env        # add your key: HF token (Option A) or OpenRouter key (Option B)
    docker compose --profile mock down
    docker compose --profile api up -d --build qdrant mlflow
The small encoders (Marqo embeddings, injection classifier, NLI, OCR; ~1.5 GB) download automatically
inside the container the first time; nothing to download by hand.

## 2. A real catalogue: Fashion Product Images (Myntra, India), from Hugging Face
    docker compose --profile jobs run --rm pipeline \
      "pip install -q datasets && python scripts/fetch_myntra.py 1500"
Then set `data.source: real` in params.yaml.

## 3. Run the evaluation and open the numbers
    docker compose --profile jobs run --rm pipeline \
      "git config --global --add safe.directory /app && dvc repro"
    docker compose --profile api up -d --build
Numbers: Reports page (http://localhost:3000/reports), artifacts/metrics/summary.json, MLflow (http://localhost:5000).

Poison-rate sweep:
    for r in 0.01 0.05 0.10; do docker compose --profile jobs run --rm pipeline \
      "git config --global --add safe.directory /app && dvc exp run -S poison.rate=$r"; done

## 4. Laptop 2 (Mac): everything in one command, encoders on the Apple GPU
    cp .env.api.example .env           # put LLM_API_KEY in it (HF token or OpenRouter key)
    bash scripts/run_eval_mac.sh       # RATES="0.10" bash scripts/run_eval_mac.sh for a single ~30 min run
Docker on macOS cannot reach the Apple GPU, so the pipeline runs in a local venv where torch uses `mps`
(`TRUSTLENS_DEVICE=cpu|mps|cuda` overrides; see `models/device.py`). Qdrant, MLflow, API, MCP and UI run in
Docker. The script checks the hosted Qwen models answer before starting, runs the 1/5/10% sweep on real
Myntra listings, writes `results/mac_api/results_table.csv` + `recall_per_attack.csv`, and
`scripts/summarize_eval.py` refuses to call the agent metrics valid if most Verifier tool calls failed
(the Colab run of Dec 2026 had 71-78% `Connection refused`: its agent metrics are not usable).
Prompt Guard 2 is gated on Hugging Face: accept its licence and put `HF_TOKEN=hf_...` in `.env`, otherwise
the ProtectAI classifier is silently used instead (say which one in the write-up).
