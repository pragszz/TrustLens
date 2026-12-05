"""HTTP calls to OpenAI-compatible model servers (vLLM, llama.cpp, hosted APIs).

Fails loudly: if the server is unreachable or rejects us, ModelServerError is raised instead of
quietly switching to the rules fallback. On Colab (Dec 2026) the vLLM server died before the Verifier
ran; every call was refused, the rules took over silently, and the agent metrics looked real.
"""
from __future__ import annotations

import time
from typing import Any

import httpx

RETRY_STATUS = {429, 500, 502, 503, 504}   # busy / restarting: worth another try
FATAL_STATUS = {401, 403, 404}             # wrong key, model name or URL: retrying won't help


class ModelServerError(RuntimeError):
    """The model server is unreachable or misconfigured. Never caught by the rules fallback."""


def _retry_after(r: httpx.Response) -> float | None:
    """Seconds a rate-limited API (429) asks us to wait, capped at 60s; None when not given."""
    try:
        return min(60.0, max(0.5, float(r.headers.get("retry-after", ""))))
    except ValueError:
        return None


def post_json(client: httpx.Client, url: str, body: dict[str, Any], attempts: int = 3,
              backoff: float = 2.0) -> dict[str, Any]:
    """POST with retries on connection errors and 429/5xx (rides out a short server hiccup).
    Other 4xx (e.g. one prompt too long) raise httpx.HTTPStatusError, a per-request error."""
    last: Exception | None = None
    for k in range(attempts):
        try:
            r = client.post(url, json=body)
            if r.status_code in FATAL_STATUS:
                raise ModelServerError(f"model server at {url} answered {r.status_code}: {r.text[:200]}")
            if r.status_code not in RETRY_STATUS:
                r.raise_for_status()
                return r.json()
            last = httpx.HTTPStatusError(f"{r.status_code} from {url}", request=r.request, response=r)
            wait = _retry_after(r)
        except httpx.TransportError as e:
            last, wait = e, None
        if k + 1 < attempts:
            time.sleep(wait if wait is not None else backoff * 2 ** k)
    raise ModelServerError(f"model server at {url} failed {attempts} times: {last!r}") from last


def check_server(base_url: str, api_key: str | None = None, timeout: float = 10.0) -> None:
    """Raise ModelServerError unless GET {base_url}/models answers 200 (run before a long stage)."""
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    url = f"{base_url.rstrip('/')}/models"
    try:
        r = httpx.get(url, headers=headers, timeout=timeout)
    except httpx.TransportError as e:
        raise ModelServerError(f"model server at {url} is unreachable: {e!r}") from e
    if r.status_code != 200:
        raise ModelServerError(f"model server at {url} answered {r.status_code}: {r.text[:200]}")
