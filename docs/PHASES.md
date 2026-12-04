# Project phases

**Phase 1 – setup and core engine (this commit set):** packaging, config, domain packs, model backends,
checks (claims, render-vs-parse diff, multi-scale OCR, injection), the engine and aggregator, sample data
and the attack generator (P1–P7), the DVC pipeline, MLflow tracking, Docker/compose, scripts, core tests.
Runs on its own: `pip install -e ".[dev]" && TRUSTLENS_PROFILE=mock pytest -q tests/test_checks.py tests/test_core.py`.
Pipeline stages that need Phase 2 (verify, index, shopping evaluation) print "skipped" until Phase 2 lands.

**Phase 2 – agents and product:** Verifier agent (LangGraph), shopping assistant, trust-aware retriever,
MCP server, FastAPI, React frontend, CI/CD workflows, integrations, HF Space, end-to-end tests.
