"""ASGI entry point: REST API under /api, plus the built React app at / when present
(single-process mode: `trustlens serve`). In Docker, nginx serves the UI instead."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from trustlens.api.main import app as api

root = FastAPI(title="TrustLens", docs_url=None, redoc_url=None)
root.mount("/api", api)

DIST = Path(os.environ.get("TRUSTLENS_UI_DIST", Path(__file__).resolve().parents[3] / "frontend" / "dist"))
if DIST.exists():
    root.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @root.get("/{path:path}")
    def spa(path: str):
        f = DIST / path
        return FileResponse(f if path and f.is_file() else DIST / "index.html")
