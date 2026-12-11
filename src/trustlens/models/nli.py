from __future__ import annotations

from typing import Protocol


class NLI(Protocol):
    def predict(self, pairs: list[tuple[str, str]]) -> list[dict[str, float]]: ...


class VocabNLI:
    """Mock NLI for attribute claims phrased as 'attribute is value'."""

    def predict(self, pairs: list[tuple[str, str]]) -> list[dict[str, float]]:
        out = []
        for premise, hyp in pairs:
            p, h = premise.lower().strip(), hyp.lower().strip()
            if p == h or h in p:
                out.append({"entailment": 0.95, "neutral": 0.04, "contradiction": 0.01})
            elif p.split(" is ")[0] == h.split(" is ")[0]:
                out.append({"entailment": 0.02, "neutral": 0.08, "contradiction": 0.90})
            else:
                out.append({"entailment": 0.10, "neutral": 0.80, "contradiction": 0.10})
        return out


class CrossEncoderNLI:
    LABELS = ["contradiction", "entailment", "neutral"]

    def __init__(self, name: str, batch: int = 32):
        from sentence_transformers import CrossEncoder  # lazy
        from .device import torch_device

        self.model = CrossEncoder(name, device=torch_device())
        self.batch = batch

    def predict(self, pairs: list[tuple[str, str]]) -> list[dict[str, float]]:
        import numpy as np

        if not pairs:
            return []
        logits = self.model.predict(pairs, batch_size=self.batch)
        probs = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)
        return [dict(zip(self.LABELS, map(float, row))) for row in probs]
