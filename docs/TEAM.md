# Team split

| Area | Person A — ML & agents (Laptop 2) | Person B — product & platform (Laptop 1) |
|---|---|---|
| Code ownership | `checks/`, `engine.py`, `aggregator.py`, `agents/verifier.py`, `models/`, `pipeline/`, `eval/` | `api/`, `frontend/`, `docker/`, `docker-compose.yml`, `retrieval/`, `agents/assistant.py`, `integrations/` |
| MCP | tool bodies (`tools.py`) | server shell, schemas, transport (`mcp_server.py`) |
| MLOps | `dvc.yaml`, MLflow experiments | compose profiles, CI/CD, README |
| Evaluation | detection, shopping, agent metrics, ablations, judge | usability test (5 users, SUS), human labels via the Review queue |

## Contracts (frozen on day 1)
1. `src/trustlens/schemas.py`: Item, TrustCard, Trace, AssistantAnswer (Pydantic; used by the API, MCP and the files).
2. The OpenAPI spec at `/api/openapi.json`. Person B builds against `TRUSTLENS_PROFILE=mock` from day 1.
3. `params.yaml` keys and the artifact file names in `dvc.yaml`.

## Rules
- Branches `feat/a-*` / `feat/b-*`; every PR is reviewed by the other person.
- `main` must pass `ci.yml` (incl. the quality gate) and start with `docker compose --profile mock up`.
- 15-minute daily sync; GitHub Projects board.
