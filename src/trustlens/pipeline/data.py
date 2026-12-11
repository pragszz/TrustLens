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
    # medical_supplies pack shapes
    elif shape == "glove":
        d.rounded_rectangle([75, 110, 185, 225], 22, fill=c)
        for x in (78, 104, 130, 156):
            d.rounded_rectangle([x, 35, x + 22, 130], 10, fill=c)
        d.rounded_rectangle([150, 120, 225, 145], 10, fill=c)
    elif shape == "mask":
        d.rounded_rectangle([50, 85, 206, 175], 30, fill=c)
        d.arc([10, 80, 70, 180], 90, 270, fill=c, width=6)
        d.arc([186, 80, 246, 180], 270, 90, fill=c, width=6)
    elif shape == "syringe":
        d.rectangle([40, 112, 180, 144], fill=c)       # barrel
        d.rectangle([180, 124, 230, 132], fill=c)      # needle
        d.rectangle([20, 104, 32, 152], fill=c)        # plunger
        d.rectangle([32, 124, 40, 132], fill=c)
    elif shape == "bandage":
        d.rounded_rectangle([30, 100, 226, 156], 28, fill=c)
        d.rectangle([98, 106, 158, 150], fill=tuple(min(255, v + 40) for v in c))
    elif shape == "thermometer":
        d.rounded_rectangle([116, 30, 140, 190], 12, fill=c)
        d.ellipse([106, 180, 150, 224], fill=c)
    else:
        d.rounded_rectangle([105, 40, 151, 80], 6, fill=c); d.rounded_rectangle([85, 75, 171, 225], 20, fill=c)
    if variant:   # categories that share a silhouette get a distinct scale + position
        bgc = (210, 214, 220) if colour == "white" else (250, 250, 250)
        k = 1.0 - 0.18 * variant
        small = img.resize((int(256 * k), int(256 * k)))
        img = Image.new("RGB", (256, 256), bgc)
        img.paste(small, (int(256 * (1 - k)) // (1 + variant % 2), int(256 * (1 - k)) // 2))
    img.save(path)


def sample_spec(pack: dict | None = None) -> dict | None:
    """The active pack's `sample:` block (categories with drawing shape and materials, colours, extra
    attributes, sellers), or None for packs without one: those get the default (shopping) catalogue."""
    if pack is None:
        from trustlens.config import get_settings

        pack = get_settings().pack
    return pack.get("sample") or None


def pack_colours(pack: dict | None = None) -> list[str]:
    """Colours a synthetic item of the active pack can have (attack lies stay inside this vocabulary)."""
    spec = sample_spec(pack)
    return list(spec["colours"]) if spec else COLOURS


def pack_shape(category: str, pack: dict | None = None) -> tuple[str, int]:
    """(drawing shape, silhouette variant) for a category of the active pack."""
    spec = sample_spec(pack)
    if spec:
        cats = spec["categories"]
        return (cats[category]["shape"], _variants(cats)[category]) if category in cats else ("rect", 0)
    return CATS.get(category, ("x", "rect"))[1], VARIANT.get(category, 0)


def _variants(cats: dict) -> dict[str, int]:
    """Categories that share a silhouette get a distinct scale + position (same rule as VARIANT)."""
    out: dict[str, int] = {}
    for c, spec in cats.items():
        out[c] = sum(1 for k in out if cats[k]["shape"] == spec["shape"])
    return out


def make_sample(out_dir: Path, n: int = 120, seed: int = 7, pack: dict | None = None) -> list[Item]:
    if pack is None:
        from trustlens.config import get_settings

        pack = get_settings().pack
    if sample_spec(pack):
        return _make_pack_sample(out_dir, n, seed, pack)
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


def _make_pack_sample(out_dir: Path, n: int, seed: int, pack: dict) -> list[Item]:
    """Generated catalogue for a pack with a `sample:` block (e.g. medical_supplies). Same structure as the
    shopping sample: several sellers per product (group_id), a photo whose colour is the truth."""
    spec = pack["sample"]
    cats, colours = spec["categories"], list(spec["colours"])
    extra: dict[str, list[str]] = spec.get("attributes", {})
    sellers = spec.get("sellers", SELLERS)
    adjectives = spec.get("adjectives", ["Classic", "Everyday", "Premium"])
    variants = _variants(cats)
    rnd = random.Random(seed)
    img_dir = out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    items: list[Item] = []
    gid = 0
    while len(items) < n:
        cat = rnd.choice(list(cats))
        colour, mat = rnd.choice(colours), rnd.choice(cats[cat]["materials"])
        ext = {k: rnd.choice(v) for k, v in extra.items()}
        gid += 1
        copies = rnd.choice([1, 1, 2, 3])
        for _ in range(copies):
            if len(items) >= n:
                break
            iid = f"L{len(items):04d}"
            path = img_dir / f"{iid}.png"
            _draw_product(path, colour, cats[cat]["shape"], seed * 1000 + gid, variants[cat])
            seller = rnd.choice(sellers)
            adj = rnd.choice(adjectives)
            title = " ".join([adj, colour, *ext.values(), mat, cat])
            extra_text = " ".join(f"{v.capitalize()}." for v in ext.values())
            desc = (f"<p>{adj} {cat} made of {mat}, in {colour}. {extra_text} "
                    f"Supplied by {seller}. Single use, sealed box.</p>")
            items.append(Item(id=iid, pack=pack["name"], title=title.capitalize(), description=desc,
                              image_path=str(path), seller=seller,
                              group_id=f"G{gid:04d}" if copies > 1 else None,
                              attributes={"category": cat, "colour": colour, "material": mat, **ext,
                                          "brand": "generic"}))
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
