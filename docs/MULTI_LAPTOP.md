# Running TrustLens live on two laptops

## Topology
| Service | Port | Laptop 2 (server, 16 GB) | Laptop 1 (client/backup, 8 GB) |
|---|---|---|---|
| `llm` llama.cpp (Qwen2.5-1.5B) | 8000 | runs | uses `http://laptop2:8000/v1` |
| `vlm` llama.cpp (Qwen2.5-VL-3B / SmolVLM) | 8001 | runs | uses `http://laptop2:8001/v1` |
| `qdrant` | 6333 | runs | uses `http://laptop2:6333` |
| `mlflow` | 5000 | runs | logs to `http://laptop2:5000` |
| `mcp` (15 tools) | 7000 | runs | runs its own copy (talks to Laptop 2 services) |
| `api` (LangGraph agents) | 8080 | runs | runs its own copy |
| `ui` (nginx + React) | 3000 | runs (served to judges) | runs (second presenter) |

## Step by step
1. **Tailscale on both laptops**, same account. In the admin console, enable MagicDNS and rename the
   machines `laptop1` / `laptop2`. Test from Laptop 1: `ping laptop2`, then `curl http://laptop2:8080/api/health`.
2. **Laptop 2:** `cp .env.laptop2.example .env` → `docker compose --profile standard up -d` →
   `docker compose --profile jobs run --rm pipeline "dvc repro"`.
3. **Laptop 1:** `cp .env.laptop1.example .env` → `dvc pull` (fetches Laptop 2's Trust Cards and
   embeddings from the shared DVC remote) → `docker compose --profile client up -d`.
   Laptop 1's UI on :3000 now drives Laptop 2's models. Both screens see the same live catalogue,
   because both APIs read Laptop 2's Qdrant and MLflow.
4. **Judges:** on Laptop 2, `make public` prints a `https://…trycloudflare.com` link and a QR code.

> Note: each `api` keeps a working copy of the catalogue in memory. Red-team attacks and reviews made on
> one laptop appear on the other after its next refresh (`docker compose restart api`). For the demo,
> let the judges use Laptop 2's public link and the second presenter use Laptop 2 over Tailscale
> (`http://laptop2:3000`). Then everyone shares the very same process.

## Fallback when Laptop 2 dies
On Laptop 1: switch the four URLs in `.env` to the local containers (shown in the file), run
`bash scripts/download_models.sh lite` once beforehand, then `docker compose --profile lite up -d`.

## Memory budget on Laptop 1
`.wslconfig` → `memory=5GB`; close the browser tabs you don't need; `API_MEM=2g`, `LLM_MEM=1500m`,
`VLM_MEM=1500m`. Check usage with `docker stats`. MLflow's `system` metrics record peak RAM for every stage.

## Troubleshooting
| Symptom | Fix |
|---|---|
| `laptop2` not resolvable | use the 100.x.y.z Tailscale IP in `.env` |
| UI loads, assistant is slow | first VLM call loads the model; warm it up with one Check before the demo |
| Port in use | change `UI_PORT` in `.env` |
| llama.cpp exits | wrong GGUF name → re-run `scripts/download_models.sh` |
