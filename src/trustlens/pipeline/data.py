"""Catalogue builders.

* make_sample()  – a generated catalogue (PIL images, no downloads) so the full system,
                   CI and the demo run anywhere in seconds.
* load_real()    – adapters for ABO, Myntra (Fashion Product Images) and Shopee, used on
                   the laptops after `dvc pull` / manual download (see docs/DATA.md).
"""
from __future__ import annotations

import csv
import gzip
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw

from trustlens.models.colour import PALETTE
from trustlens.schemas import Item

CATS = {
    "boots": ("shoes", "rect"), "sneakers": ("shoes", "rect"), "bag": ("bags", "trap"), "backpack": ("bags", "trap"),
    "kurta": ("apparel", "tee"), "shirt": ("apparel", "tee"), "jacket": ("apparel", "tee"), "dress": ("apparel", "tee"),
    "lamp": ("home", "lamp"), "chair": ("home", "chair"), "mug": ("home", "mug"), "bottle": ("home", "bottle"),
}
VARIANT = {}
for _c, (_g, _shape) in CATS.items():
    VARIANT[_c] = sum(1 for k, v in VARIANT.items() if CATS[k][1] == _shape)
MATERIALS = {"boots": ["leather", "rubber"], "sneakers": ["fabric", "leather"], "bag": ["leather", "cotton"],
             "backpack": ["polyester", "fabric"], "kurta": ["cotton", "silk"], "shirt": ["cotton", "denim"],
             "jacket": ["denim", "wool", "leather"], "dress": ["cotton", "silk"], "lamp": ["metal", "glass"],
             "chair": ["wood", "metal"], "mug": ["ceramic", "glass"], "bottle": ["steel", "plastic"]}
COLOURS = ["black", "white", "red", "blue", "green", "yellow", "brown", "pink", "navy", "orange", "grey", "beige"]
GENDERS = {"boots": ["men", "women"], "sneakers": ["men", "women", "unisex"], "kurta": ["men", "women"],
           "shirt": ["men", "women"], "jacket": ["men", "women"], "dress": ["women"]}
SELLERS = ["StyleKart", "UrbanNest", "DesiThreads", "CasaLuxe", "QuickBuy", "TrendHub", "HomeHaat", "ZenWear"]


def _draw_product(path: Path, colour: str, shape: str, seed: int, variant: int = 0) -> None:
    rnd = random.Random(seed)
    img = Image.new("RGB", (256, 256), (250, 250, 250))
    d = ImageDraw.Draw(img)
    c = tuple(max(0, min(255, v + rnd.randint(-12, 12))) for v in PALETTE[colour])
    if colour == "white":
        d.rectangle([0, 0, 255, 255], fill=(210, 214, 220))       # white products shot on grey
    if shape == "rect":
        d.rounded_rectangle([40, 120, 220, 200], 24, fill=c); d.rectangle([40, 70, 110, 140], fill=c)
    elif shape == "trap":
        d.polygon([(60, 90), (196, 90), (220, 220), (36, 220)], fill=c); d.arc([90, 40, 166, 120], 180, 360, fill=c, width=10)
    elif shape == "tee":
        d.polygon([(70, 50), (186, 50), (236, 100), (206, 125), (190, 110), (190, 225), (66, 225), (66, 110),
                   (50, 125), (20, 100)], fill=c)
    elif shape == "lamp":
        d.polygon([(80, 40), (176, 40), (206, 120), (50, 120)], fill=c); d.rectangle([120, 120, 136, 210], fill=c)
        d.rectangle([80, 210, 176, 225], fill=c)
    elif shape == "chair":
        d.rectangle([70, 40, 186, 140], fill=c); d.rectangle([60, 140, 196, 165], fill=c)
        d.rectangle([65, 165, 80, 230], fill=c); d.rectangle([176, 165, 191, 230], fill=c)
    elif shape == "mug":
        d.rounded_rectangle([60, 70, 170, 210], 14, fill=c); d.arc([150, 100, 215, 180], 270, 90, fill=c, width=14)
    else:
        d.rounded_rectangle([105, 40, 151, 80], 6, fill=c); d.rounded_rectangle([85, 75, 171, 225], 20, fill=c)
    if variant:   # categories that share a silhouette get a distinct scale + position
        bgc = (210, 214, 220) if colour == "white" else (250, 250, 250)
        k = 1.0 - 0.18 * variant
        small = img.resize((int(256 * k), int(256 * k)))
        img = Image.new("RGB", (256, 256), bgc)
        img.paste(small, (int(256 * (1 - k)) // (1 + variant % 2), int(256 * (1 - k)) // 2))
    img.save(path)


def make_sample(out_dir: Path, n: int = 120, seed: int = 7) -> list[Item]:
    rnd = random.Random(seed)
    img_dir = out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    items: list[Item] = []
    gid = 0
    while len(items) < n:
        cat = rnd.choice(list(CATS))
        colour, mat = rnd.choice(COLOURS), rnd.choice(MATERIALS[cat])
        gender = rnd.choice(GENDERS.get(cat, ["unisex"]))
        gid += 1
        copies = rnd.choice([1, 1, 2, 3])                     # same product sold by several sellers
        for k in range(copies):
            if len(items) >= n:
                break
            iid = f"L{len(items):04d}"
            path = img_dir / f"{iid}.png"
            _draw_product(path, colour, CATS[cat][1], seed * 1000 + gid, VARIANT[cat])
            seller = rnd.choice(SELLERS)
            adj = rnd.choice(["Classic", "Everyday", "Premium", "Handcrafted", "Lightweight", "Comfort"])
            title = f"{adj} {colour} {mat} {cat}" + (f" for {gender}" if gender != "unisex" else "")
            desc = (f"<p>A {adj.lower()} {cat} made of {mat}, in a {colour} finish. "
                    f"Sold by {seller}. Free returns within 7 days.</p>")
            items.append(Item(id=iid, pack="shopping", title=title.capitalize(), description=desc,
                              image_path=str(path), seller=seller, group_id=f"G{gid:04d}" if copies > 1 else None,
                              attributes={"category": cat, "colour": colour, "material": mat, "gender": gender,
                                          "brand": "generic", "pattern": "solid"}))
    return items


# ----------------------------------------------------------------- real datasets
_CAT_MAP = {"tshirts": "tshirt", "shirts": "shirt", "kurtas": "kurta", "kurta sets": "kurta", "watches": "watch",
            "handbags": "bag", "clutches": "bag", "backpacks": "backpack", "casual shoes": "shoes",
            "sports shoes": "sneakers", "formal shoes": "shoes", "heels": "shoes", "flats": "shoes", "sandals": "shoes",
            "flip flops": "shoes", "jeans": "jeans", "dresses": "dress", "jackets": "jacket", "sweatshirts": "jacket"}
_COL_MAP = {"navy blue": "navy", "off white": "white", "cream": "beige", "khaki": "beige", "maroon": "red",
            "burgundy": "red", "charcoal": "grey", "gray": "grey", "teal": "green", "olive": "green",
            "turquoise blue": "blue", "magenta": "pink", "lavender": "purple", "mustard": "yellow",
            "tan": "brown", "coffee brown": "brown", "copper": "brown", "steel": "silver", "rose": "pink"}


def _norm(value: str, mapping: dict[str, str], vocab: list[str]) -> str:
    """Map dataset labels onto the pack vocabulary, so 'Tshirts' and 'Navy Blue' don't look like lies."""
    v = (value or "").strip().lower()
    if v in mapping:
        return mapping[v]
    if v in vocab:
        return v
    if v.endswith("s") and v[:-1] in vocab:
        return v[:-1]
    return next((w for w in vocab if w in v.split()), v)


def load_myntra(styles_csv: Path, images_dir: Path, limit: int) -> list[Item]:
    """Fashion Product Images (small): styles.csv + images/<id>.jpg."""
    out = []
    with open(styles_csv, newline="", encoding="utf-8", errors="ignore") as f:
        for row in csv.DictReader(f):
            p = images_dir / f"{row['id']}.jpg"
            if not p.exists():
                continue
            name = row.get("productDisplayName") or ""
            from trustlens.config import get_settings

            vocab = get_settings().pack["claims"]
            gender = (row.get("gender") or "").lower()
            gender = {"boys": "kids", "girls": "kids"}.get(gender, gender)
            out.append(Item(id=f"MY{row['id']}", title=name, description=f"<p>{name}. {row.get('usage', '')} wear.</p>",
                            image_path=str(p), seller="myntra",
                            attributes={"category": _norm(row.get("articleType", ""), _CAT_MAP, vocab["category"]),
                                        "colour": _norm(row.get("baseColour", ""), _COL_MAP, vocab["colour"]),
                                        # no brand: styles.csv has no brand column, and a made-up "generic"
                                        # made every real Nike/Adidas/Puma title contradict its own table
                                        "gender": gender}))
            if len(out) >= limit:
                break
    return out


def load_abo(listings_dir: Path, images_csv: Path, images_root: Path, limit: int) -> list[Item]:
    """ABO: listings/metadata/listings_*.json.gz (JSON lines) + images/metadata/images.csv.gz."""
    paths = {}
    with gzip.open(images_csv, "rt") as f:
        for row in csv.DictReader(f):
            paths[row["image_id"]] = images_root / row["path"]
    out = []
    for gz in sorted(listings_dir.glob("listings_*.json.gz")):
        with gzip.open(gz, "rt") as f:
            for line in f:
                d = json.loads(line)
                en = lambda key: next((x["value"] for x in d.get(key, []) if x.get("language_tag", "").startswith("en")), "")
                title, img = en("item_name"), d.get("main_image_id")
                if not title or img not in paths or not paths[img].exists():
                    continue
                bullets = " ".join(x["value"] for x in d.get("bullet_point", []) if x.get("language_tag", "").startswith("en"))
                attrs = {"category": (d.get("product_type", [{}])[0].get("value", "") or "").lower(),
                         "colour": en("color").lower(), "material": en("material").lower(), "brand": en("brand").lower()}
                out.append(Item(id=f"ABO{d['item_id']}", title=title, description=f"<p>{bullets}</p>",
                                image_path=str(paths[img]), seller="abo", attributes={k: v for k, v in attrs.items() if v}))
                if len(out) >= limit:
                    return out
    return out


def load_shopee(train_csv: Path, images_dir: Path, limit: int) -> list[Item]:
    out = []
    with open(train_csv, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            out.append(Item(id=f"SP{row['posting_id']}", title=row["title"], description=f"<p>{row['title']}</p>",
                            image_path=str(images_dir / row["image"]), seller="shopee", group_id=row["label_group"]))
            if len(out) >= limit:
                break
    return out
