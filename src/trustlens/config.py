"""Loads params.yaml + the active domain pack + environment overrides.

Environment variables (set per laptop in .env, see docs/MULTI_LAPTOP.md):
  TRUSTLENS_PROFILE   mock | lite | standard
  TRUSTLENS_PACK      shopping | documents
  LLM_URL             OpenAI-compatible endpoint (llama.cpp server), e.g. http://laptop2:8000/v1
  VLM_URL             same server or a second one for the VLM
  LLM_API_KEY/LLM_MODEL, VLM_API_KEY/VLM_MODEL   hosted open-weight models instead of llama.cpp
  JUDGE_MODEL/JUDGE_URL/JUDGE_API_KEY   independent judge model (different family), defaults to LLM host
  QDRANT_URL          http://laptop2:6333  (empty -> embedded local Qdrant in ./artifacts/qdrant)
  MLFLOW_TRACKING_URI http://laptop2:5000  (empty -> tracking disabled)
  DATA_DIR / ARTIFACTS_DIR
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(os.environ.get("TRUSTLENS_ROOT", Path(__file__).resolve().parents[2]))
PACK_DIR = Path(__file__).parent / "packs"


@dataclass
class Settings:
    params: dict[str, Any]
    pack: dict[str, Any]
    profile: str
    data_dir: Path
    artifacts_dir: Path
    llm_url: str | None = None
    vlm_url: str | None = None
    qdrant_url: str | None = None
    mlflow_uri: str | None = None
    llm_api_key: str | None = None
    vlm_api_key: str | None = None
    llm_model: str = "llm"
    vlm_model: str = "vlm"
    judge_url: str | None = None
    judge_api_key: str | None = None
    judge_model: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def models(self) -> dict[str, Any]:
        return self.params["models"].get(self.profile, self.params["models"]["mock"])

    @property
    def mock(self) -> bool:
        return self.profile == "mock"


def load_pack(name: str) -> dict[str, Any]:
    path = PACK_DIR / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Unknown domain pack '{name}'. Available: {[p.stem for p in PACK_DIR.glob('*.yaml')]}")
    return yaml.safe_load(path.read_text())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    params_path = Path(os.environ.get("TRUSTLENS_PARAMS", ROOT / "params.yaml"))
    params = yaml.safe_load(params_path.read_text())
    profile = os.environ.get("TRUSTLENS_PROFILE", params.get("profile", "mock"))
    pack_name = os.environ.get("TRUSTLENS_PACK", params.get("domain_pack", "shopping"))
    data_dir = Path(os.environ.get("DATA_DIR", ROOT / "data"))
    art = Path(os.environ.get("ARTIFACTS_DIR", ROOT / "artifacts"))
    art.mkdir(parents=True, exist_ok=True)
    return Settings(
        params=params,
        pack=load_pack(pack_name),
        profile=profile,
        data_dir=data_dir,
        artifacts_dir=art,
        llm_url=os.environ.get("LLM_URL") or None,
        vlm_url=os.environ.get("VLM_URL") or os.environ.get("LLM_URL") or None,
        qdrant_url=os.environ.get("QDRANT_URL") or None,
        mlflow_uri=os.environ.get("MLFLOW_TRACKING_URI") or None,
        # hosted open-weight models (HF Inference Providers, OpenRouter, Alibaba Model Studio, Together...)
        llm_api_key=os.environ.get("LLM_API_KEY") or None,
        vlm_api_key=os.environ.get("VLM_API_KEY") or os.environ.get("LLM_API_KEY") or None,
        llm_model=os.environ.get("LLM_MODEL") or "llm",
        vlm_model=os.environ.get("VLM_MODEL") or "vlm",
        # Judge: a DIFFERENT model family from the assistant (e.g. Llama vs Qwen); same host by default
        judge_url=os.environ.get("JUDGE_URL") or os.environ.get("LLM_URL") or None,
        judge_api_key=os.environ.get("JUDGE_API_KEY") or os.environ.get("LLM_API_KEY") or None,
        judge_model=os.environ.get("JUDGE_MODEL") or None,
    )


def reset_settings() -> None:
    get_settings.cache_clear()
