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
