# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

TrustLens is a domain-agnostic trust layer that screens untrusted multimodal content (product listings, documents) before an AI is allowed to use it. It flags items whose image, text and structured fields disagree, and items carrying hidden instructions aimed at the AI.

## Read first: this checkout is Phase 1 only

`README.md` describes the finished system. Only **Phase 1** (core engine, pipeline, model backends, tests) is in the repo (see `docs/PHASES.md`). These are referenced by the README, `dvc.yaml`, `cli.py`, the Makefile or docker but **do not exist yet** (Phase 2):

- `src/trustlens/{agents/,retrieval/,api/,mcp_server.py,runtime.py,tools.py}`
- `frontend/`, `integrations/`, `.github/workflows/`, `docs/{CICD,INTEGRATE,DEMO}.md`, `scripts/make_sample_data.py` (sample data actually comes from `pipeline/data.py:make_sample`)

Consequences:
- **Works:** `pip install -e ".[dev]"`, `pytest`, `ruff`, and running pipeline stages via `python -m trustlens.pipeline.stages ...` or `trustlens pipeline ...`.
- **Broken until Phase 2:** `make install` (fails at `cd frontend`), `make demo`, `make ui`, `trustlens serve|demo|mcp`, and the `api`/`mcp`/`ui`/`jobs` docker compose services (they run `trustlens serve`/`mcp`, build `frontend/`, or call `dvc repro`).
- **`dvc repro` / `make pipeline`:** the `trust`, `index` and `evaluate` stages in `dvc.yaml` list Phase 2 files as deps, so expect DVC to refuse them. Use the Python stage runner instead.
- Inside `stages.py`, `verify` and the retrieval/assistant half of `evaluate` catch `ImportError` and print "skipped", so the pipeline runs end to end without Phase 2.

## Commands

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"            # mock profile: no model downloads. Real backends: ".[models,tracking]"

pytest -q                           # all tests
pytest tests/test_checks.py         # fast unit tests (render_diff, injection rules)
pytest tests/test_checks.py::test_injection_rules   # single test
ruff check .                        # lint (line length 110, py310 target)

# pipeline stages (default order: sample poison embed screen verify calibrate index queries evaluate)
TRUSTLENS_PROFILE=mock python -m trustlens.pipeline.stages            # all
TRUSTLENS_PROFILE=mock python -m trustlens.pipeline.stages screen calibrate
python -m trustlens.pipeline.stages trust   # = screen -> verify -> calibrate, deletes aggregator.json first
```

Tests: `tests/conftest.py` sets `TRUSTLENS_PROFILE=mock` and points `DATA_DIR`/`ARTIFACTS_DIR` at a temp dir when it is imported, so prefixing pytest with the env var is redundant. Any test that uses the session fixture `built` first runs the whole pipeline on a freshly generated catalogue. Phase 1 assertions are recall ≥ 0.6 and false quarantine ≤ 0.1. The README's stricter CI quality gate (0.85 / 5% / zero hijacks) belongs to Phase 2 `ci.yml` and isn't enforced here.

## Configuration

- `params.yaml` holds every knob (profile, pack, data, poison, verifier, aggregator, retrieval, models per profile). Its keys are a frozen team contract.
- Env vars override it (`config.py`): `TRUSTLENS_PROFILE` (`mock|lite|standard`), `TRUSTLENS_PACK` (`shopping|documents`), `LLM_URL`, `VLM_URL`, `QDRANT_URL`, `MLFLOW_TRACKING_URI`, `DATA_DIR`, `ARTIFACTS_DIR`, `TRUSTLENS_ROOT`, `TRUSTLENS_PARAMS`.
- `ROOT` is derived from `__file__`, so `params.yaml` is only found with an editable install or with `TRUSTLENS_ROOT` set.
- `get_settings()` and every model getter in `models/__init__.py` are `lru_cache`d. After changing env vars in-process, call `config.reset_settings()` and `models.reset_models()`.
- `.env.laptop{1,2}.example` cover the two-laptop deployment (Laptop 2 hosts llama.cpp, Qdrant and MLflow; Laptop 1 reaches them over Tailscale). Details are in `docs/MULTI_LAPTOP.md`.

## Architecture

**Flow:** `Item` (`schemas.py`) → `Catalogue.screen()` (`engine.py`) computes a dict of up to 8 signals per item → `Aggregator.verdict()` (`aggregator.py`) → `TrustCard` with verdict `trusted | suspicious | quarantined`. In Phase 2, items in the borderline band (`verifier.borderline_high`, excluding hard-rule hits) go to the LangGraph Verifier agent.

- **Batch-first engine.** `Catalogue` holds all items plus image and text embedding matrices. `screen()` calls the injection classifier and OCR on whole batches, then for each item computes:
  - image–text similarity z-score
  - three witnesses per claim (text, attribute table, zero-shot image)
  - unverifiable premium brand
  - injection in visible text, hidden text and OCR'd image text
  - cross-listing conflicts, using pHash near-duplicates and `group_id` siblings
- **`checks/text.py:render_diff`** splits HTML into (visible, hidden) text using CSS hiding, `hidden`/`aria-hidden`, comments and zero-width characters. Claim extraction and injection scanning both depend on it, and it is the key check for the `documents` pack.
- **Claims** (`checks/claims.py`) are extracted by rules against the pack's closed vocabulary. The title wins over the description.
- **The aggregator is the only fitted component**: a logistic model over `SIGNALS` plus a bias. A hard rule (injection prob ≥ `verifier.hard_injection`) forces quarantine and trust ≤ 0.05. The `calibrate` stage fits weights and thresholds on the dev split and writes `artifacts/aggregator.json`. **When that file exists it overrides the `params.yaml` weights.** The `trust` stage deletes it before re-screening; running `screen` alone does not.
- **Adding a signal** touches four places: `SIGNALS` in `aggregator.py`, `aggregator.weights` in `params.yaml`, the `checks:` toggle in each pack YAML, and the computation in `Catalogue.screen()`.
- **Domain packs** (`src/trustlens/packs/*.yaml`) are the only domain-specific part. Each sets the claim vocabulary, zero-shot attributes, premium brands, which checks are on, and which attacks apply. The engine code stays generic.
- **Model backends** (`models/`) are Protocols, each with a `mock` test double and a real CPU implementation, picked by profile in `models/__init__.py`:
  - The mock `HashEmbedder` only encodes colour, so zero-shot runs on colour alone in mock.
  - `SidecarOCR` reads `<image>.ocr.json` files written by the attack generator.
  - `PixelVLM`/`RulesLLM` are used whenever the profile is mock or no URL is set.
  - Mock metrics are plumbing checks, never research results.
- **Pipeline** (`pipeline/stages.py`, mirrored by `dvc.yaml`): each stage loads only the models it needs, runs in batches and exits, to keep peak RAM low on an 8 GB laptop. `Catalogue.save(parts=...)` writes only the files a stage owns, because DVC forbids two stages writing the same output. Keep that rule for new stages.
- **Data and attacks**: `pipeline/data.py` generates a synthetic catalogue with PIL images, or loads ABO/Myntra/Shopee under `data/raw` (see `docs/DATA.md`). `pipeline/attacks.py` generates seeded attacks P1–P7. P6 renders real pixels (small print, faint text, nearest-neighbour scaling payload), so it also works against real OCR. The dev/test split is by product group.
- **Tracking**: `tracking.py` wraps MLflow and becomes a no-op when `MLFLOW_TRACKING_URI` is empty. Evaluation writes `artifacts/metrics/*.json` and appends to `artifacts/metrics/history.jsonl`.

## Team conventions (docs/TEAM.md)

- `schemas.py`, the `params.yaml` keys and the artifact file names in `dvc.yaml` are frozen contracts shared by the API, MCP and frontend.
- Ownership:
  - **Person A (ML and agents):** `checks/`, `engine.py`, `aggregator.py`, `models/`, `pipeline/`, `eval/`, agents/verifier.
  - **Person B (platform):** `api/`, `frontend/`, `docker/`, compose, `retrieval/`, assistant, integrations.
- Branches are `feat/a-*` and `feat/b-*`. The other person reviews every PR.
