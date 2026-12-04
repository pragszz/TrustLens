# Phase 2 – agents and product

Unzip these files into the ROOT of the cloned repo (the folder that has `pyproject.toml`).
They only ADD files; nothing from Phase 1 is overwritten.

Then:
  pip install -e ".[dev]"
  TRUSTLENS_PROFILE=mock pytest -q            # all tests, incl. API, MCP and the quality gate
  cd frontend && npm install && npm run build && cd ..
  TRUSTLENS_PROFILE=mock trustlens demo       # http://localhost:8080
