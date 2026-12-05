from __future__ import annotations

import hashlib
import re
from typing import Protocol

import numpy as np
from PIL import Image

from .colour import dominant_colour


class Embedder(Protocol):
    dim: int
    def embed_texts(self, texts: list[str]) -> np.ndarray: ...
    def embed_images(self, paths: list[str]) -> np.ndarray: ...


def _norm(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return m / n


class HashEmbedder:
    """Mock: hashed bag-of-words for text; an image is described by the colour its
    pixels actually show, then embedded like text. Deterministic and download-free."""
    dim = 256

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        for tok in re.findall(r"[a-z0-9]+", text.lower()):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            v[h % self.dim] += 1.0
        return v

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        return _norm(np.stack([self._vec(t) for t in texts]))

    def embed_images(self, paths: list[str]) -> np.ndarray:
        descs = []
        for p in paths:
            try:
                im = Image.open(p)
                # colour word + a coarse silhouette signature (4x4 occupancy grid)
                g = np.asarray(im.convert("L").resize((4, 4)), dtype=np.float32)
                shape = " ".join(f"cell{k}" for k, v in enumerate(g.flatten()) if v < 225)
                descs.append(f"{dominant_colour(im) or ''} {dominant_colour(im) or ''} {shape}")
            except Exception:
                descs.append("")
        return _norm(np.stack([self._vec(d) for d in descs]))


class MarqoEmbedder:
    """Marqo-Ecommerce-Embeddings-B via OpenCLIP (203M params, 768-d, Apache-2.0)."""

    def __init__(self, name: str, batch: int = 32):
        import open_clip  # lazy: only on laptops
        import torch

        self.torch = torch
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(name)
        self.tokenizer = open_clip.get_tokenizer(name)
        from .device import torch_device

        self.device = torch_device()   # cuda | mps (Apple GPU) | cpu
        self.model = self.model.to(self.device).eval()
        self.batch = batch
        self.dim = self.model.text_projection.shape[1] if hasattr(self.model, "text_projection") else 768

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        out = []
        with self.torch.no_grad():
            for i in range(0, len(texts), self.batch):
                t = self.tokenizer(texts[i:i + self.batch]).to(self.device)
                out.append(self.model.encode_text(t, normalize=True).cpu().numpy())
        return np.concatenate(out)

    def embed_images(self, paths: list[str]) -> np.ndarray:
        out = []
        with self.torch.no_grad():
            for i in range(0, len(paths), self.batch):
                ims = [self.preprocess(Image.open(p).convert("RGB")) for p in paths[i:i + self.batch]]
                out.append(self.model.encode_image(self.torch.stack(ims).to(self.device), normalize=True).cpu().numpy())
        return np.concatenate(out)
