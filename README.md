# TrustLens

**A domain-agnostic trust layer for AI that reads untrusted multimodal content.**
TrustLens checks every item (a product listing, a document, a page) *before* an AI is allowed to use it.
It flags content that lies (its image, text and structured fields disagree) and content that hides
instructions aimed at the AI: hidden HTML text, faint text in images, and image-scaling payloads.

Flagship pack: **Shopping** (AI shopping assistants). Second pack: **Documents** (papers, resumes).

```
listing ─► batch screen ─► Verifier agent (borderline only) ─► Trust Card ─► trust-aware retriever ─► assistant
            claims · 3 witnesses · render-vs-parse diff · multi-scale OCR · injection scan · siblings
```

| Piece | Where |
|---|---|
| Checks, aggregator, engine | `src/trustlens/{checks,engine.py,aggregator.py}` |
| Verifier agent (LangGraph) · shopping assistant | `src/trustlens/agents/` |
| Trust-aware corrective hybrid retriever | `src/trustlens/retrieval/` |
| MCP server (15 tools) | `src/trustlens/mcp_server.py` |
| REST API + SSE | `src/trustlens/api/` |
| DVC pipeline · MLflow tracking | `dvc.yaml`, `params.yaml`, `src/trustlens/pipeline/`, `src/trustlens/tracking.py` |
| Docker · compose profiles | `docker/`, `docker-compose.yml` |
| CI/CD | `.github/workflows/{ci,cd,eval}.yml` |
| Web app (React) | `frontend/` |
| Integrations (SDK, LangChain, LlamaIndex, MCP) | `integrations/` |
| Docs | `docs/` |

---

## 0. See it in 2 minutes (any laptop, no Docker, no models)

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cd frontend && npm install && npm run build && cd ..
TRUSTLENS_PROFILE=mock trustlens demo                       # Windows: set TRUSTLENS_PROFILE=mock
```
Open **http://localhost:8080**. On first start it generates a sample catalogue (240 listings, 36 attacks),
runs the full pipeline and serves the app. `mock` uses honest test-double models (pixel colour reader,
regex injection scanner, perfect-OCR sidecars) — it proves the plumbing, **not** the research numbers.

Run the tests (they include the quality gate): `TRUSTLENS_PROFILE=mock pytest -q`.

---

## 1. Prerequisites (both laptops)

| Tool | Why | Install |
|---|---|---|
| Docker Desktop (Windows: WSL2 backend) | runs every service | docker.com |
| Git + Python 3.11 + Node 20 | dev, DVC, frontend | — |
| Tailscale (free) | the two laptops find each other on any network | tailscale.com → log in with the same account on both |
| `pip install "huggingface_hub[cli]" dvc dvc-gdrive` | model + data downloads | — |

**8 GB laptop (Laptop 1), Windows:** create `%UserProfile%\.wslconfig` with
```
[wsl2]
memory=5GB
```
then `wsl --shutdown`. This keeps Docker from starving the OS.

---

## 2. One-time setup

```bash
git clone <your-repo> trustlens && cd trustlens
cp .env.laptop2.example .env          # on Laptop 2   (Laptop 1: cp .env.laptop1.example .env)
```

**Models** (into `./models`, stable names `llm.gguf`, `vlm.gguf`, `vlm-mmproj.gguf`, `judge.gguf`):
```bash
bash scripts/download_models.sh standard --judge     # Laptop 2 (~8 GB)
bash scripts/download_models.sh lite                 # Laptop 1 (~2.5 GB)
```
Prompt Guard 2 is gated: accept Meta's licence on its Hugging Face page and run `huggingface-cli login`.
If you can't, TrustLens falls back to `protectai/deberta-v3-base-prompt-injection-v2` automatically.

**Data.** Start with the generated sample (`data.source: sample` in `params.yaml`). For the real catalogue
(ABO + Myntra + Shopee) follow `docs/DATA.md`, then set `data.source: real`.

**DVC remote** (shared by both laptops): edit `.dvc/config` (Google Drive folder id, DagsHub, or ssh to
Laptop 2), then `dvc push` / `dvc pull`.

---

## 3. Run it

| Where | Command | What runs |
|---|---|---|
| Laptop 2 (server) | `docker compose --profile standard up -d` | llama.cpp (LLM + VLM), Qdrant, MLflow, API, MCP, UI |
| Laptop 1 (normal) | `docker compose --profile client up -d` | UI + API + MCP, using Laptop 2's models over Tailscale |
| Laptop 1 (fallback) | edit 4 URLs in `.env` (see file) → `docker compose --profile lite up -d` | everything local, SmolVLM-500M |
| Any machine | `docker compose --profile mock up -d --build` (set `APP_EXTRAS=` in `.env`) | no models |
| **One laptop + model APIs** | `cp .env.api.example .env` → `docker compose --profile api up -d` | agents on hosted open-weight Qwen models; encoders local |

**One laptop, hosted open-weight models (no GGUF downloads, no local LLM):**
`cp .env.api.example .env`, put in an API key (Hugging Face Inference Providers, OpenRouter or Alibaba
Model Studio, all OpenAI-compatible), then `docker compose --profile api up -d`. The agents call Qwen
models over the API, and the small encoders still run locally (~1.5 GB RAM), so even the 8 GB laptop is enough.
Keep `lite` as the offline fallback in case the internet fails during the demo.

Then build the trusted catalogue with the pipeline (runs inside a container that mounts the repo):
```bash
docker compose --profile jobs run --rm pipeline "dvc repro"
```
UI: **http://localhost:3000** · API docs: **http://localhost:8080/api/docs** · MLflow: **http://localhost:5000** ·
MCP: **http://localhost:7000/mcp**

Public link for judges (free Cloudflare quick tunnel + QR code):
```bash
docker compose --profile standard --profile public up -d && bash scripts/public_link.sh
```

`make help` lists shortcuts for all of the above.

---

## 4. How the agents run in real time across two laptops

Everything is a network service, so it does not matter which laptop it runs on. Services find each other
through `.env`. Laptop 1's `.env` points to `http://laptop2:...`, which is Laptop 2's Tailscale name.

```
judge's phone ─https─► cloudflared ─► ui (nginx) ─/api─► api (FastAPI + LangGraph agents)
                                                         ├─► mcp tools ─► llm/vlm (llama.cpp :8000/:8001)
Laptop 1 ui+api ──── Tailscale ──────────────────────────┤─► qdrant :6333
                                                         └─► mlflow :5000 (traces of every agent step)
```
Evidence streams to the browser over Server-Sent Events, so each check shows up live. Both presenters can
use the same system at once. Details, ports and troubleshooting: `docs/MULTI_LAPTOP.md`.

---

## 5. CI/CD — from a push to numbers on screen

1. **`ci.yml`** (GitHub runners, every push and PR): ruff, pytest (mock), frontend type-check + build,
   `dvc repro` on the sample, metrics posted to the job summary, a **quality gate** (recall ≥ 0.85,
   false quarantine ≤ 5%, zero hijacks), Docker builds and a container smoke test.
2. **`cd.yml`** (merge to `main`):
   - build the images and push them to GHCR
   - deploy on **Laptop 2** through a **self-hosted runner** (`docker compose pull && up -d`)
   - smoke test: a fresh hidden-text injection must come back quarantined
   - run `dvc repro evaluate` with the real models, logged to MLflow
   - the **Reports page** shows the new numbers, stamped with the commit
3. **`eval.yml`** (nightly, Laptop 2): poison-rate sweeps at 1/5/10%, the Llama judge, `dvc push`.
4. Release tags also update the optional **Hugging Face Space** backup (`deploy/hf-space`).

Setup (runner, secrets, GHCR): `docs/CICD.md`.

---

## 6. Use it in an existing project

```python
from trustlens_client import TrustLensFilter        # integrations/trustlens_client.py
docs = my_existing_retriever.invoke(query)           # unchanged
safe = TrustLensFilter("http://laptop2:8080/api").transform_documents(docs)
```
LlamaIndex (`TrustLensPostprocessor`), plain REST, the Python SDK and MCP (Claude Desktop config in
`integrations/mcp/`) are in `docs/INTEGRATE.md`. Live before/after demo:
`python integrations/examples/existing_rag_app.py "green boots" [--trust]`.

---

## 7. Switch domain

`TRUSTLENS_PACK=documents` uses `src/trustlens/packs/documents.yaml` (render-vs-parse diff for hidden
prompts in PDFs). Add a domain by writing one YAML file: schema, claim vocabulary, checks, attacks.

## 8. Layout of results

`artifacts/metrics/summary.json` (detection, shopping, agent metrics) · `artifacts/trust_cards.jsonl` ·
`artifacts/traces.jsonl` (agent trajectories) · `artifacts/redteam_escapes.jsonl` (attacks that got
through, fed back into calibration) · `artifacts/human_labels.jsonl` (Review-queue decisions).

## Team

Person A (ML & agents, Laptop 2) · Person B (product & platform, Laptop 1). Contracts and the day-by-day
plan: `docs/TEAM.md`. Judge demo script: `docs/DEMO.md`.
