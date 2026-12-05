"""Model backends behind small interfaces.

Every backend has a `mock` implementation so the whole system (API, MCP, agents, DVC
pipeline, CI) runs with zero downloads, and a real CPU implementation used on the
laptops (profiles `lite` / `standard`). The mock backends are honest test doubles,
not oracles: the mock VLM really looks at pixels (dominant colour) and answers
"unknown" for anything it cannot see. Numbers from mock mode are plumbing checks,
never results.
"""
from __future__ import annotations

from functools import lru_cache

from trustlens.config import get_settings

from .embeddings import Embedder, HashEmbedder, MarqoEmbedder
from .injection import InjectionClassifier, RegexInjection, HFInjection
from .nli import NLI, VocabNLI, CrossEncoderNLI
from .ocr import OCR, SidecarOCR, RapidOCRMultiScale
from .vlm import VLM, PixelVLM, OpenAIVLM
from .llm import LLM, RulesLLM, OpenAILLM


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    s = get_settings()
    return HashEmbedder() if s.mock else MarqoEmbedder(s.models["embedder"])


@lru_cache(maxsize=1)
def get_injection() -> InjectionClassifier:
    s = get_settings()
    if s.mock:
        return RegexInjection()
    return HFInjection(s.models["injection"], s.models.get("injection_fallback"))


@lru_cache(maxsize=1)
def get_nli() -> NLI:
    s = get_settings()
    return VocabNLI() if s.mock else CrossEncoderNLI(s.models["nli"])


class _NoOCR:
    def read(self, path: str) -> dict[str, str]:
        return {"full": "", "contrast": "", "downscaled": ""}


@lru_cache(maxsize=1)
def get_ocr() -> OCR:
    s = get_settings()
    if s.mock:
        return SidecarOCR()
    try:
        return RapidOCRMultiScale()
    except Exception as e:   # OCR package missing on this machine: image-text checks are skipped, not fatal
        import warnings

        warnings.warn(f"RapidOCR unavailable ({e!r}); image-injection OCR checks disabled")
        return _NoOCR()


@lru_cache(maxsize=1)
def get_vlm() -> VLM:
    s = get_settings()
    if s.mock or not s.vlm_url:
        return PixelVLM()
    return OpenAIVLM(s.vlm_url, model=s.vlm_model, api_key=s.vlm_api_key)


@lru_cache(maxsize=1)
def get_llm() -> LLM:
    s = get_settings()
    if s.mock or not s.llm_url:
        return RulesLLM()
    return OpenAILLM(s.llm_url, model=s.llm_model, api_key=s.llm_api_key)


@lru_cache(maxsize=1)
def get_judge() -> LLM:
    """Independent judge (different model family). RulesLLM when no JUDGE_MODEL is set: the judge
    agent then grades with rules and labels its output `mode: rules`."""
    s = get_settings()
    if s.mock or not s.judge_url or not s.judge_model:
        return RulesLLM()
    return OpenAILLM(s.judge_url, model=s.judge_model, api_key=s.judge_api_key)


def reset_models() -> None:
    for f in (get_embedder, get_injection, get_nli, get_ocr, get_vlm, get_llm, get_judge):
        f.cache_clear()
