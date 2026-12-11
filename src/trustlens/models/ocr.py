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

from PIL import Image, ImageFilter

MODEL_INPUT_SIZES = [(384, 384), (224, 224)]   # typical VLM / CLIP preprocess sizes


class OCR(Protocol):
    def read(self, path: str) -> dict[str, str]: ...


def flatten_background(img: Image.Image, radius: int = 6, floor: float = 3.0, gain: float = 20.0) -> Image.Image:
    """Contrast pass for faint text: estimate the local background, keep only what differs from it,
    stretch that difference to full strength and redraw it dark-on-white, whatever the original
    colours were. Text ~14 levels off its background becomes black on white. (Replaces
    equalize+autocontrast, which could not read the faint P6 variant on real product photos.)"""
    import numpy as np

    rgb = img.convert("RGB")
    a = np.asarray(rgb, dtype=np.float32)
    bg = np.asarray(rgb.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32)
    diff = np.abs(a - bg).max(axis=2)
    return Image.fromarray((255 - np.clip((diff - floor) * gain, 0, 255)).astype(np.uint8))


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
        contrast = self._text(flatten_background(img))
        downs = []
        for size in MODEL_INPUT_SIZES:
            for method in (Image.NEAREST, Image.BILINEAR, Image.BICUBIC):
                small = img.resize(size, method).resize(img.size, Image.NEAREST)
                downs.append(self._text(small))
        downscaled = max(downs, key=len) if downs else ""
        return {"full": full, "contrast": contrast, "downscaled": downscaled}
