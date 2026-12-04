"""Download a real product catalogue: Fashion Product Images (Myntra, India) from Hugging Face.

    python scripts/fetch_myntra.py 1500
writes data/raw/myntra/styles.csv + data/raw/myntra/images/<id>.jpg  (what pipeline/data.py expects)
No Kaggle account needed. Balanced across article types so every category has enough listings.
"""
import csv
import sys
from collections import Counter
from pathlib import Path

from datasets import load_dataset   # pip install datasets

N = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
KEEP = {"Tshirts", "Shirts", "Kurtas", "Watches", "Handbags", "Casual Shoes", "Sports Shoes", "Jeans",
        "Dresses", "Jackets", "Backpacks", "Heels", "Sandals", "Flats", "Formal Shoes", "Sweatshirts"}
out = Path("data/raw/myntra")
(out / "images").mkdir(parents=True, exist_ok=True)
ds = load_dataset("ashraq/fashion-product-images-small", split="train", streaming=True)
per_type = max(20, N // len(KEEP))
count, rows = Counter(), []
for ex in ds:
    t = ex.get("articleType")
    if t not in KEEP or count[t] >= per_type or not ex.get("productDisplayName"):
        continue
    img = ex["image"].convert("RGB")
    if min(img.size) < 60:
        continue
    img = img.resize((img.width * 3, img.height * 3))      # tiny thumbnails -> readable by OCR / VLM
    img.save(out / "images" / f"{ex['id']}.jpg", quality=92)
    rows.append({k: ex.get(k, "") for k in ("id", "gender", "masterCategory", "subCategory", "articleType",
                                              "baseColour", "season", "year", "usage", "productDisplayName")})
    count[t] += 1
    if len(rows) >= N:
        break
with open(out / "styles.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print(f"saved {len(rows)} listings to {out} ({dict(count)})")
