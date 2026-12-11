"""MLflow wrapper that degrades to a no-op (CI, laptops without a tracking server)."""
from __future__ import annotations

import json
import os
import subprocess
from contextlib import contextmanager
from typing import Any

from trustlens.config import get_settings


def _mlflow():
    if not get_settings().mlflow_uri:
        return None
    try:
        import mlflow

        mlflow.set_tracking_uri(get_settings().mlflow_uri)
        return mlflow
    except Exception:
        return None


def git_commit() -> str:
    sha = os.environ.get("GITHUB_SHA")
    if sha:
        return sha[:8]
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "local"


@contextmanager
def run(experiment: str, name: str, params: dict[str, Any] | None = None):
    m = _mlflow()
    if m is None:
        yield None
        return
    m.set_experiment(experiment)
    try:
        m.enable_system_metrics_logging()
    except Exception:
        pass
    with m.start_run(run_name=name) as r:
        m.set_tags({"git_commit": git_commit(), "profile": get_settings().profile,
                    "pack": get_settings().pack["name"]})
        if params:
            m.log_params({k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in params.items()})
        yield r


def log_metrics(metrics: dict[str, float]) -> None:
    m = _mlflow()
    if m is not None and m.active_run():
        m.log_metrics({k: float(v) for k, v in metrics.items() if isinstance(v, (int, float))})


def log_artifact(path: str) -> None:
    m = _mlflow()
    if m is not None and m.active_run():
        m.log_artifact(path)


def log_trace(trace) -> None:
    m = _mlflow()
    if m is None:
        return
    try:
        with m.start_span(name=f"verify:{trace.item_id}") as span:
            span.set_inputs({"item_id": trace.item_id})
            for c in trace.tool_calls:
                with m.start_span(name=c.tool) as s:
                    s.set_inputs(c.args)
                    s.set_outputs({"ok": c.ok, "summary": c.output_summary, "latency_ms": c.latency_ms})
            span.set_outputs({"verdict": str(trace.final_verdict), "reason": trace.reason_text})
    except Exception:
        pass
