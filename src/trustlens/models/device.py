"""Which torch device the local encoders use: CUDA (NVIDIA), MPS (Apple Silicon GPU) or CPU.

Override with TRUSTLENS_DEVICE=cpu|cuda|mps. Docker on macOS cannot reach the Apple GPU, so on a Mac
run the pipeline natively (scripts/run_eval_mac.sh) to get `mps`.
"""

from __future__ import annotations

import os
from functools import lru_cache

# ops MPS does not implement yet run on CPU instead of crashing (must be set before torch loads)
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")


@lru_cache(maxsize=1)
def torch_device() -> str:
    forced = os.environ.get("TRUSTLENS_DEVICE", "auto").strip().lower()
    if forced and forced != "auto":
        return forced
    import torch

    if torch.cuda.is_available():
        return "cuda"
    mps = getattr(torch.backends, "mps", None)
    if mps is not None and mps.is_available():
        return "mps"
    return "cpu"
