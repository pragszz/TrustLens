"""Vision-language grounding: what does the image actually show?"""
from __future__ import annotations

import base64
import json
import re
from typing import Protocol

import httpx
from PIL import Image

from .colour import dominant_colour


class VLM(Protocol):
    def ground(self, image_path: str, vocab: dict[str, list[str]]) -> dict[str, str]: ...


class PixelVLM:
    """Mock VLM that only reports what pixels can honestly tell: the dominant colour.
    Everything else is 'unknown' -> claims become 'unverifiable', never faked."""

    def ground(self, image_path: str, vocab: dict[str, list[str]]) -> dict[str, str]:
        seen = {k: "unknown" for k in vocab}
        try:
            c = dominant_colour(Image.open(image_path))
        except Exception:
            c = None
        if c and "colour" in vocab:
            seen["colour"] = c
        return seen


PROMPT = """You are a strict product photo inspector. Look ONLY at the image.
For each attribute, choose exactly one value from its list, or "unknown" if the image
does not show it clearly. Do not guess brands unless a logo or name is visible.
Return JSON only, with these keys: {keys}.
Allowed values:
{vocab}
"""


class OpenAIVLM:
    """Any OpenAI-compatible server (llama.cpp `llama-server` with an mmproj, Ollama, vLLM)."""

    def __init__(self, base_url: str, model: str = "vlm", timeout: float = 120.0, api_key: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.client = httpx.Client(timeout=timeout, headers=headers)

    def ground(self, image_path: str, vocab: dict[str, list[str]]) -> dict[str, str]:
        b64 = base64.b64encode(open(image_path, "rb").read()).decode()
        prompt = PROMPT.format(keys=list(vocab), vocab="\n".join(f"- {k}: {v}" for k, v in vocab.items()))
        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                {"type": "text", "text": prompt},
            ]}],
        }
        r = self.client.post(f"{self.base_url}/chat/completions", json=body)
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", text, re.S)
        data = json.loads(m.group(0)) if m else {}
        return {k: str(data.get(k, "unknown")).lower() for k in vocab}
