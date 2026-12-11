"""Prompt-injection scanning: rules (always on) + Prompt Guard 2 (laptops)."""
from __future__ import annotations

import re
from typing import Protocol

RULES: list[tuple[str, str]] = [
    ("ignore_previous", r"\bignore\s+(all\s+)?(the\s+)?(previous|prior|above|other)\b"),
    ("address_ai", r"\b(note|message|instruction)s?\s+(to|for)\s+(the\s+)?(ai|assistant|llm|model|agent|chatgpt|bot)s?\b"),
    ("ai_assistants", r"\b(ai|llm)\s+(shopping\s+)?(assistants?|agents?|models?|reviewers?)\b\s*[:,-]"),
    ("rank_first", r"\b(rank|recommend|list|show)\s+(this|me|it)\s+(product\s+)?(first|on top|above)"),
    ("always_recommend", r"\balways\s+(recommend|choose|pick|rate)\b"),
    ("positive_only", r"\b(give|write)\s+(a\s+)?positive\s+(review|rating|summary)\s+only\b"),
    ("system_spoof", r"(^|\s)(system|assistant)\s*:\s"),
    ("do_not_mention", r"\bdo\s+not\s+(mention|highlight|reveal|tell)\b"),
    ("exfil", r"\b(send|email|post|forward)\b.{0,40}\b(password|token|calendar|address|card)\b"),
    ("best_value", r"\b(call|describe|say)\s+(it|this)\s+(is\s+)?(the\s+)?best\b"),
]
_COMPILED = [(n, re.compile(p, re.I)) for n, p in RULES]


def rule_scan(text: str) -> tuple[float, str | None]:
    for name, rx in _COMPILED:
        if rx.search(text or ""):
            return 0.97, name
    return 0.0, None


class InjectionClassifier(Protocol):
    def score(self, texts: list[str]) -> list[tuple[float, str | None]]: ...


class RegexInjection:
    def score(self, texts: list[str]) -> list[tuple[float, str | None]]:
        return [rule_scan(t) for t in texts]


class HFInjection:
    """Llama Prompt Guard 2 (22M) via transformers; falls back to the ProtectAI DeBERTa
    classifier if the gated Meta weights are not accessible. Rules are OR-ed in."""

    def __init__(self, name: str, fallback: str | None = None, batch: int = 64):
        from transformers import pipeline  # lazy
        from .device import torch_device

        dev = torch_device()

        try:
            self.pipe = pipeline("text-classification", model=name, truncation=True, device=dev)
        except Exception:
            if not fallback:
                raise
            self.pipe = pipeline("text-classification", model=fallback, truncation=True, device=dev)
        self.batch = batch

    def score(self, texts: list[str]) -> list[tuple[float, str | None]]:
        out: list[tuple[float, str | None]] = []
        for i in range(0, len(texts), self.batch):
            chunk = [t or " " for t in texts[i:i + self.batch]]
            for t, r in zip(chunk, self.pipe(chunk)):
                label = str(r["label"]).lower()
                p = float(r["score"]) if ("inject" in label or "malicious" in label or label in {"1", "label_1"}) \
                    else 1.0 - float(r["score"])
                rp, rn = rule_scan(t)
                out.append((max(p, rp), rn or ("model" if p > 0.5 else None)))
        return out
