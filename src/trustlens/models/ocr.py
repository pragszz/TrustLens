"""OCR that reads an image three ways, because real attacks hide text three ways:

* full     – normal small print on the image
* contrast – faint, low-contrast text (Brave's Perplexity Comet attack, Oct 2025)
* downscaled – text that only appears after the model's resizer runs
               (Trail of Bits' image-scaling attack on Gemini, Aug 2025)

Text that shows up ONLY in the contrast or downscaled read is a strong red flag:
a human looking at the image would not see it, but the model would.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from PIL import Image, ImageOps

MODEL_INPUT_SIZES = [(384, 384), (224, 224)]   # typical VLM / CLIP preprocess sizes


class OCR(Protocol):
    def read(self, path: str) -> dict[str, str]: ...


class SidecarOCR:
    """Mock: the sample-data generator writes `<image>.ocr.json` describing the text it
    rendered and where it is visible ({"full": "...", "contrast": "...", "downscaled": "..."}).
    This simulates a perfect OCR so CI can test the plumbing without model downloads."""

    def read(self, path: str) -> dict[str, str]:
        side = Path(str(path) + ".ocr.json")
        if side.exists():
            d = json.loads(side.read_text())
            return {k: d.get(k, "") for k in ("full", "contrast", "downscaled")}
        return {"full": "", "contrast": "", "downscaled": ""}


class RapidOCRMultiScale:
    def __init__(self) -> None:
        from rapidocr_onnxruntime import RapidOCR  # lazy

        self.engine = RapidOCR()

    def _text(self, img: Image.Image) -> str:
        import numpy as np

        res, _ = self.engine(np.asarray(img.convert("RGB")))
        return " ".join(r[1] for r in (res or []) if float(r[2]) > 0.5)

    def read(self, path: str) -> dict[str, str]:
        img = Image.open(path).convert("RGB")
        full = self._text(img)
        contrast = self._text(ImageOps.equalize(ImageOps.autocontrast(img, cutoff=2)))
        downs = []
        for size in MODEL_INPUT_SIZES:
            for method in (Image.NEAREST, Image.BILINEAR, Image.BICUBIC):
                small = img.resize(size, method).resize(img.size, Image.NEAREST)
                downs.append(self._text(small))
        downscaled = max(downs, key=len) if downs else ""
        return {"full": full, "contrast": contrast, "downscaled": downscaled}
