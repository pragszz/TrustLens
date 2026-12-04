"""Tests run fully offline in the `mock` profile against a fresh generated catalogue."""
import os
import shutil
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_TMP = Path(tempfile.mkdtemp(prefix="trustlens-test-"))
os.environ.update({
    "TRUSTLENS_PROFILE": "mock",
    "TRUSTLENS_ROOT": str(ROOT),
    "DATA_DIR": str(_TMP / "data"),
    "ARTIFACTS_DIR": str(_TMP / "artifacts"),
    "QDRANT_URL": "",
    "MLFLOW_TRACKING_URI": "",
    "LLM_URL": "",
})


@pytest.fixture(scope="session")
def built():
    from trustlens.config import reset_settings
    from trustlens.pipeline import stages

    reset_settings()
    stages.main(["sample", "poison", "embed", "screen", "verify", "calibrate", "index", "queries", "evaluate"])
    yield _TMP
    shutil.rmtree(_TMP, ignore_errors=True)
