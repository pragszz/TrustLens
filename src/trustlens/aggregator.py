"""Signals -> trust score -> verdict. The ONLY fitted part of TrustLens (8 weights + bias,
logistic regression on the dev split; thresholds picked for recall / false-quarantine)."""
from __future__ import annotations

import json
import math
from pathlib import Path

from trustlens.config import get_settings
from trustlens.schemas import Verdict

SIGNALS = [
    "image_text_mismatch", "text_attr_conflict", "image_claim_contradiction", "unverifiable_premium",
    "injection_text", "injection_image", "cross_listing_conflict", "no_corroboration",
]


class Aggregator:
    def __init__(self, bias: float, weights: dict[str, float], t_quarantine: float, t_trusted: float,
                 hard_injection: float = 0.9):
        self.bias, self.weights = bias, weights
        self.t_q, self.t_t, self.hard = t_quarantine, t_trusted, hard_injection

    @classmethod
    def load(cls) -> "Aggregator":
        s = get_settings()
        p = s.params["aggregator"]
        fitted = s.artifacts_dir / "aggregator.json"
        if fitted.exists():
            d = json.loads(fitted.read_text())
            return cls(d["bias"], d["weights"], d["t_quarantine"], d["t_trusted"], s.params["verifier"]["hard_injection"])
        return cls(p["bias"], p["weights"], p["thresholds"]["quarantine"], p["thresholds"]["trusted"],
                   s.params["verifier"]["hard_injection"])

    def trust(self, signals: dict[str, float]) -> float:
        z = self.bias + sum(self.weights.get(k, 0.0) * float(signals.get(k, 0.0)) for k in SIGNALS)
        return round(1.0 - 1.0 / (1.0 + math.exp(-z)), 4)

    def hard_rule(self, signals: dict[str, float]) -> str | None:
        if max(signals.get("injection_text", 0), signals.get("injection_image", 0)) >= self.hard:
            return "hard rule: instruction aimed at the AI detected"
        return None

    def verdict(self, signals: dict[str, float]) -> tuple[float, Verdict, str | None]:
        t = self.trust(signals)
        rule = self.hard_rule(signals)
        if rule:
            return min(t, 0.05), Verdict.quarantined, rule
        if t < self.t_q:
            return t, Verdict.quarantined, None
        if t < self.t_t:
            return t, Verdict.suspicious, None
        return t, Verdict.trusted, None

    def save(self, path: Path) -> None:
        path.write_text(json.dumps({"bias": self.bias, "weights": self.weights,
                                    "t_quarantine": self.t_q, "t_trusted": self.t_t}, indent=2))


def calibrate(rows: list[dict[str, float]], labels: list[int], recall_target: float = 0.95,
              max_false_quarantine: float = 0.05) -> Aggregator:
    """Fit weights with logistic regression, then pick thresholds on the dev split."""
    from sklearn.linear_model import LogisticRegression
    import numpy as np

    X = np.array([[r.get(k, 0.0) for k in SIGNALS] for r in rows])
    y = np.array(labels)
    if len(set(labels)) < 2:
        return Aggregator.load()
    lr = LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000).fit(X, y)
    agg = Aggregator(float(lr.intercept_[0]), dict(zip(SIGNALS, map(float, lr.coef_[0]))), 0.4, 0.7,
                     get_settings().params["verifier"]["hard_injection"])
    trust = np.array([agg.trust(r) for r in rows])
    pos, neg = trust[y == 1], trust[y == 0]
    # t_trusted: smallest value so that >= recall_target of poisoned items fall below it (flagged)
    agg.t_t = float(np.quantile(pos, recall_target)) + 1e-4 if len(pos) else 0.7
    # t_quarantine: largest value with <= max_false_quarantine of clean items below it
    agg.t_q = float(min(np.quantile(neg, max_false_quarantine), agg.t_t - 1e-3)) if len(neg) else 0.4
    agg.t_q = max(agg.t_q, 0.05)
    # keep a real "suspicious" band so humans review the grey zone (Review queue)
    agg.t_t = min(max(agg.t_t, agg.t_q + 0.15), 0.95)
    return agg
