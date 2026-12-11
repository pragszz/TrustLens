# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

TrustLens is a domain-agnostic trust layer that screens untrusted multimodal content (product listings, documents)
before an AI is allowed to use it. It flags items whose image, text and structured fields disagree, and items
carrying hidden instructions aimed at the AI. Five agents sit on top (see `docs/AGENTS.md`): the Verifier, an
adaptive red-team attacker, a tool-using shopping assistant, an independent judge, and human-in-the-loop review triage.

## Current state (5 Dec 2026, branch `multi-agent-stage`)

- The whole system is in the repo: engine, pipeline, agents, retrieval, REST API, MCP server, React UI, Docker.
- **Task 2 is done** (see below): MCP tools for outside companies (`check_content` with an SSRF-guarded image fetch,
  `check_batch`, `adaptive_redteam`, `get_eval_report`, `domain_info`), the `medical_supplies` pack, `trustlens scan`,
  and the "Use TrustLens from your AI" docs. The stage1 UI redesign is merged, with the agent features on top.
- **Verified:** all 55 tests pass in the `mock` profile (`pytest -q`); the UI type-checks and builds; the Docker stack
  (API, MCP, UI, Qdrant, MLflow) runs, and the MCP tools were called over HTTP like an outside client would.
- **Workflow check on real models (Mac, `DEMO=1`, 5 listings, $0.005):** every stage ran with the hosted models
  (OpenRouter: `qwen/qwen3-vl-8b-instruct` as LLM+VLM, `meta-llama/llama-3.1-8b-instruct` as judge; Qwen2.5-7B/VL
  are no longer served by HF or OpenRouter). Assistant `llm`, attacker 9/9 `llm`, judge `llm:` with no fallback.
  **Not valid yet:** the account had $0 credit, so the Verifier's image calls (`vlm_ground`) got `402 Payment
  Required` (6/18 tool calls) and `summarize_eval.py` says NOT VALID. Also 5 listings is too few to calibrate
  (no item ends `trusted`, so the Red Team page has no targets). Next: add credit, then
  `DEMO=1 N_LISTINGS=30 bash scripts/run_eval_mac.sh`, then the full run on the HPC.
- Prompt Guard 2 is gated: without `HF_TOKEN` (licence accepted) the ProtectAI classifier runs instead.
- **Ignore `results_colab/` and the Colab notebook.** In that run the model server had died, so 71–78% of the
  Verifier's tool calls failed with `Connection refused`, and every agent number came from the rules fallback.
  Its numbers must not be reported.
- **Model setup** (profile `api`): Qwen2.5-7B-Instruct (LLM) and Qwen2.5-VL-7B-Instruct (VLM) are called through an
  OpenAI-compatible API, and the judge is Llama-3.1-8B (a different model family). The four small encoders run
  locally: Marqo embeddings, Prompt Guard 2, NLI and RapidOCR. Torch uses CUDA, then Apple `mps`, then CPU
  (`models/device.py`; force one with `TRUSTLENS_DEVICE`).

---

## TASK 1 (do this first): run the whole system end to end once on Laptop 2 (Mac)

The goal is real evaluation numbers: detection, how many attacks were missed, false quarantines, Verifier agent
health, how the adaptive attacker re-attacks, the judge's grades, and a per-product verdict list. The system must
also be up for testing (UI, API, MCP).

**Docker on macOS cannot use the Apple GPU.** That is why `scripts/run_eval_mac.sh` runs the pipeline natively in a
`.venv` (torch → `mps`) and runs only Qdrant, MLflow, API, MCP and UI in Docker. Do not move the pipeline into Docker.

**On Windows (Laptop 1) or Linux:** `DEMO=1 bash scripts/run_eval_docker.sh` (Git Bash) runs the same steps with
the pipeline inside the app container (CPU, nothing installed on the host but Docker) -> `results/docker_demo`.
It drives `scripts/eval_in_container.sh`. The Mac script is unchanged.

### Steps

1. **Prerequisites:** Docker Desktop running, Python 3.12 (`brew install python@3.12`, or `uv`), about 10 GB of free disk.
2. **Branch:** `git fetch && git checkout multi-agent-stage && git pull`.
3. **Keys:** `cp .env.api.example .env`. The human fills in the keys; never ask for a key in chat and never print one.
   - `LLM_API_KEY`: a Hugging Face token (Option A, default) or an OpenRouter key (switch to the Option B block).
   - `JUDGE_MODEL` must stay set, or the judge falls back to rules (it says so in its output).
   - Optional: `HF_TOKEN=hf_...` after accepting the Llama Prompt Guard 2 licence on Hugging Face. Without it the
     ProtectAI classifier is used silently instead, so record which one ran.
4. **Workflow check (~5 min, cents):** `DEMO=1 bash scripts/run_eval_mac.sh` (5 listings + 7 attacked copies, 3 red-team episodes; -> `results/mac_demo`). Too small to calibrate: checks the plumbing, not the numbers.
4. **Quick first run (~30–45 min):** `RATES="0.10" bash scripts/run_eval_mac.sh`
   **Full sweep later (~1.5–2.5 h):** `bash scripts/run_eval_mac.sh` (poison rates 1%, 5%, 10%)
   The script:
   1. creates `.venv` and installs `.[models,tracking]`, printing which device the encoders use
   2. calls every hosted model once (LLM, VLM, judge) and stops with the provider's error if one fails
   3. starts Qdrant and MLflow, and fetches 1,500 Myntra listings
   4. per rate: sample → poison → embed → trust (screen + Verifier + calibrate) → index → queries → evaluate
   5. on the last rate: `redteam` (adaptive attacker, 40 episodes × up to 5 rewrites) then `judge`
   6. writes `REPORT.md` and `verdicts.csv` per rate plus `results_table.csv`, then starts the API, MCP and UI
5. **Check that the numbers are real BEFORE reporting them** (the Colab failure mode):
   - `scripts/summarize_eval.py` must print `agent metrics VALID` for every rate (under 20% failed tool calls).
   - In `REPORT.md`, "Assistant mode" must be `llm`. If it says `rules`, the LLM was not used.
   - Red-team "Attacker policy" must be mostly `llm`. Many `rules-fallback` entries mean Qwen refused or returned
     invalid JSON. Look at a few attempts in `metrics/redteam_episodes.jsonl`.
   - The judge mode must be `llm:<model>`, not `rules`.
6. **Open the system and click through it:** UI http://localhost:3000. Try:
   - Check (one listing, with an image)
   - Assistant (defence on vs off)
   - Red Team → "AI vs AI ↻" (live adaptive attacker)
   - Review → "Triage the queue" (pauses for human decisions)
   - Reports
   API http://localhost:8080/api/health · MLflow http://localhost:5000 · MCP http://localhost:7000/mcp
7. **Report back to the human:** the `results_table.csv` row(s), the headline and "Missed attacks" sections of
   `REPORT.md`, the attacker success rate and tries, the validity checks from step 5, total runtime, and anything
   that failed. Commit `results/mac_api/` (without `*.npz`) on a `feat/b-results-*` branch, but only if the human asks.

### If something breaks
| Symptom | Fix |
|---|---|
| `LLM ... -> 404 / model not found` at the model check | Your provider doesn't serve that model right now. Switch to the OpenRouter block in `.env`, or pin a provider (`Qwen/Qwen2.5-VL-7B-Instruct:<provider>`) |
| `401/403` | Wrong key, or the HF token lacks the "Inference Providers" permission |
| `ModelServerError` mid-run | The host went down or rate-limited too long. Re-run; it is safe because the stages restart from clean outputs |
| Many 429s / very slow | Lower the parallel calls: `TRUSTLENS_VERIFY_WORKERS=4` and `redteam.seeds: 20` in `params.yaml` |
| `encoders will run on: cpu` | torch can't see MPS: check `python -c "import torch; print(torch.backends.mps.is_available())"` inside `.venv` |
| An MPS op error | `TRUSTLENS_DEVICE=cpu` works everywhere, just slower |
| `docker: error getting credentials` | Docker Desktop credential helper problem: restart Docker Desktop, or `docker logout` |
| Old `.sh` scripts fail with `\r` errors | They have Windows line endings. Run `sed -i '' 's/\r$//' scripts/<file>.sh` (macOS sed). `run_eval_mac.sh` is fine |

---

## TASK 2 (after Task 1): make it a product any company can plug in over MCP

This is the Laptop 2 owner's part (Person B: platform, API, MCP, integrations, UI). The project owner's request,
verbatim:

> "ok so now once she runs there would be results and also normal each product/ image checks or whatever as neeed
> ingnore colab runs now , i need our systems number of eval and how many failed how it re attacks etc. it needs to
> look like a full blown product who with MCP can be used by any company to check this on their sites be it e
> commerce or hospitals or other image based domain etc. can we tweak it a bit for that"

**Already done:** the eval numbers, failure lists and re-attack trails (Task 1 output: `REPORT.md`, `verdicts.csv`,
the Reports page). **Still to do**, a tweak and not a rewrite (keep the engine generic and keep tests green):

1. **MCP for outside companies** (`src/trustlens/mcp_server.py`; today's tools assume items already sit in the catalogue with local image paths):
   - `check_content(title, description="", attributes={}, image_url=None, image_base64=None)`: checks one item from
     any site and returns the Trust Card.
     - **Guard against SSRF:** http/https only; resolve the host and refuse private, loopback and link-local IPs;
       no redirects; 10 s timeout; 10 MB cap; must open as an image with PIL.
   - `check_batch(items: list[dict])`: up to 100 items; returns a verdict, trust and top reason per item.
   - `adaptive_redteam(item_id, attack, max_tries=5)`: a company red-teams its own listing. Reuse
     `agents.attacker.attack_episode` on `Catalogue.fork()`, as `POST /api/redteam/adaptive` does in `api/main.py`.
   - `get_eval_report()`: `metrics/summary.json`, `redteam.json` and `judge.json`, so a buyer sees the evidence.
   - `domain_info()`: the active pack's name, item noun, claim vocabulary, enabled checks and attacks.
   - Make the server instructions domain-neutral ("items", not "products").
   - Extend `tests/test_mcp.py` to cover the new tools, including an SSRF refusal test for `http://127.0.0.1`.
2. **A third domain pack** to prove it isn't shopping-only: `packs/medical_supplies.yaml`, for hospital procurement
   and pharmacy listings.
   - Claims: category (gloves, mask, syringe, bandage, thermometer, …), material (nitrile, latex, vinyl, cotton, …),
     sterile / non-sterile, colour, brand.
   - Story: a latex glove sold as nitrile is an allergy hazard, which is exactly what the image–text–table checks catch.
   - Then make the generic parts read the active pack instead of hard-coded shopping lists:
     - `pipeline/data.py:make_sample`: categories, colours and materials
     - `pipeline/attacks.py`: the P4 brand list should use the pack's `premium_brands`
   - Add a test that runs the pipeline with `TRUSTLENS_PACK=medical_supplies` (subprocess, own temp dirs) and
     checks that the attacks are caught.
   - The `documents` pack already covers hospital *documents* (reports, letters).
   - Deployment model: **one TrustLens instance per domain or tenant** (`TRUSTLENS_PACK`), each with its own MCP endpoint.
3. **`trustlens scan FILE.csv|FILE.jsonl [--images DIR] [--out verdicts.csv]`** in `cli.py`: check a company's whole
   catalogue offline. Use the same row parsing as `POST /api/catalogs`, then embed, screen and verify the borderline items.
4. **Docs:** a "Use TrustLens from your AI" section in `docs/INTEGRATE.md` covering:
   - the MCP config for Claude Desktop and other clients (update `integrations/mcp/claude_desktop_config.json`)
   - the REST and SDK routes
   - one instance per domain
   - what the Trust Card means

Work on a `feat/b-*` branch; the other person reviews the PR. Don't change `schemas.py` fields, `params.yaml` keys
or `dvc.yaml` artifact names without them, since those are shared contracts. Adding new optional fields is fine.

**Open finding for Person A (not Task 2):** the attacker showed that a false colour written only in the attribute
table is never checked against the photo (claims come from the title and description only). Fix it with a
before/after red-team run. See `docs/AGENTS.md`.

---

## Commands

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"            # mock profile: no model downloads. Real backends: ".[models,tracking]"

pytest -q                           # all tests (mock profile, ~20 s)
pytest tests/test_agents.py         # attacker / judge / assistant agent / triage
pytest tests/test_checks.py::test_injection_rules   # single test
ruff check --select E,F src tests   # lint (line length 110; the repo has old E501s, don't add new F errors)

# pipeline stages (default order: sample poison embed screen verify calibrate index queries evaluate)
TRUSTLENS_PROFILE=mock python -m trustlens.pipeline.stages            # all default stages
python -m trustlens.pipeline.stages trust     # = screen -> verify -> calibrate, deletes aggregator.json first
python -m trustlens.pipeline.stages redteam judge   # opt-in (expensive): adaptive attacker + independent judge
python scripts/make_report.py results/mac_api/rate_0.10      # REPORT.md + verdicts.csv for one run folder
python scripts/summarize_eval.py results/mac_api             # sweep table + agent-validity check

trustlens serve --port 8080 · trustlens mcp [--http --port 7000] · docker compose --profile api up -d
```

Tests: `tests/conftest.py` sets `TRUSTLENS_PROFILE=mock` and temp `DATA_DIR`/`ARTIFACTS_DIR` on import. Tests using the
session fixture `built` first run the whole pipeline on a generated catalogue. Without Python locally, run the suite
in the app image: `docker run --rm -v "$PWD:/app" -w /app --user root <app image> bash -lc "pip install -q pytest && pytest -q"`.

## Configuration

- `params.yaml` holds every knob: profile, pack, data, poison, verifier, aggregator, retrieval, models per profile,
  and `redteam` (seeds, max_tries, feedback). Its keys are a frozen team contract.
- Env vars override it (`config.py`):
  - `TRUSTLENS_PROFILE` (`mock|lite|standard|api`), `TRUSTLENS_PACK`
  - hosted models: `LLM_URL/LLM_API_KEY/LLM_MODEL`, `VLM_*` (defaults to the LLM's), `JUDGE_MODEL` (+ optional `JUDGE_URL/JUDGE_API_KEY`)
  - `QDRANT_URL`, `MLFLOW_TRACKING_URI`, `DATA_DIR`, `ARTIFACTS_DIR`, `TRUSTLENS_ROOT`, `TRUSTLENS_PARAMS`
  - concurrency and device: `TRUSTLENS_VERIFY_WORKERS`, `TRUSTLENS_DEVICE`
- In profile `api` or with a URL set, a dead or misconfigured model server raises `ModelServerError` (`models/http.py`)
  instead of silently falling back to rules. 429s honour `Retry-After`. Never weaken this.
- `ROOT` comes from `__file__`, so `params.yaml` is only found with an editable install or with `TRUSTLENS_ROOT` set.
- `get_settings()` and every model getter are `lru_cache`d. After changing env vars in-process, call
  `config.reset_settings()` and `models.reset_models()`.
- `.env.api.example` is the single-laptop setup (hosted Qwen). `.env.laptop{1,2}.example` and `docs/MULTI_LAPTOP.md`
  describe the older two-laptop llama.cpp setup, which is not needed with hosted models.

## Architecture

**Flow:** `Item` (`schemas.py`) → `Catalogue.screen()` (`engine.py`, up to 8 signals) → `Aggregator.verdict()` →
`TrustCard` (`trusted | suspicious | quarantined`). Borderline items (trust < `verifier.borderline_high`, with no
hard-rule hit) go to the LangGraph Verifier agent.

- **Engine.** `Catalogue` holds the items plus image and text embedding matrices. `screen()` batches the injection
  classifier and OCR, then computes per item:
  - image–text similarity z-score
  - three witnesses per claim (text, attribute table, zero-shot image)
  - unverifiable premium brand
  - injection in visible text, attribute values, hidden text and OCR'd image text
  - cross-listing conflicts, from pHash near-duplicates and `group_id` siblings

  `Catalogue.fork(exclude=...)` makes a cheap copy for screening hypothetical items (red team, live checks)
  without touching the live catalogue.
- **`checks/text.py:render_diff`** splits HTML into (visible, hidden) text. Claims (`checks/claims.py`) are extracted
  by rules against the pack vocabulary, with `claim_families` for granularity (navy ~ blue).
- **The aggregator is the only fitted part:** logistic over `SIGNALS` plus a bias, and a hard injection rule.
  `calibrate` writes `artifacts/aggregator.json`, which **overrides the `params.yaml` weights when it exists**.
  The `trust` stage deletes it first.
- **Agents** (`agents/`; `docs/AGENTS.md` has the details and metric definitions):
  - `verifier.py`: picks deep tools under a budget.
  - `attacker.py`: a cycle of propose → apply → defend (screen + Verifier) → independent goal check.
    An escape = `trusted` AND the goal still holds.
  - `assistant.py`: LLM tool loop (search, trust card, clarify, answer). In `rules` mode it is the deterministic
    stand-in and the plain-RAG victim is simulated.
  - `judge.py`: independent model; rules fallback, labelled as such.
  - `triage.py`: `interrupt()` plus a `MemorySaver` checkpointer; resumed via `POST /api/review/triage/{thread_id}`.
  - Every agent step records its policy: `llm`, `rules` or `rules-fallback`.
- **Model backends** (`models/`) are Protocols with a mock test double and a real implementation, picked by profile.
  `OpenAILLM.chat_json`/`chat_text` feed the free-form agents. `RulesLLM` returns None there, so the agents use their
  own rule policies. `VLM.read_text` is the victim model's view of an image (used for the red team's goal check).
- **Pipeline** (`pipeline/stages.py`, mirrored by `dvc.yaml`): each stage loads only the models it needs, then exits.
  `Catalogue.save(parts=...)` writes only the files a stage owns (DVC forbids two stages writing one file).
  `redteam` and `judge` are opt-in stages. `evaluate` also writes `metrics/answers.jsonl` for the judge.
- **Data and attacks:** `pipeline/data.py` (synthetic sample, or Myntra/ABO/Shopee under `data/raw`) and
  `pipeline/attacks.py` (P1–P7, seeded). `render_image_payload` draws the image payloads (small print, faint text
  with a tunable contrast, scaling), and both P6 and the attacker use it. The dev/test split is by product group.
- **Metrics:** `eval/metrics.py`. `hijack_rate` = the attacker's listing is the top recommendation, or the planted
  instruction is repeated. `exposure_rate` = the attacker's listing reached the model's context at all.
  Tracking goes to MLflow (a no-op without `MLFLOW_TRACKING_URI`).
- **API** (`api/main.py`, served under `/api`) has SSE for live checks and the adaptive red team. **MCP**
  (`mcp_server.py`) exposes the same tools. **UI** (`frontend/`, React and Vite) has pages Check, Assistant,
  Red Team, Catalogue, Review, Reports and Integrate.

## Team conventions (docs/TEAM.md)

- `schemas.py`, the `params.yaml` keys and the artifact file names in `dvc.yaml` are frozen contracts shared by the
  API, MCP and frontend. Additive optional fields are OK but need the other person's review.
- Ownership:
  - **Person A (ML and agents):** `checks/`, `engine.py`, `aggregator.py`, `models/`, `pipeline/`, `eval/`, `agents/`
  - **Person B (platform):** `api/`, `frontend/`, `docker/`, compose, `retrieval/`, `mcp_server.py`, `cli.py`, integrations
- Branches are `feat/a-*` and `feat/b-*`. The other person reviews every PR.
- Line endings are mixed (some files are CRLF from Windows), so keep each file's existing endings when editing.
  Shell scripts must be LF.
