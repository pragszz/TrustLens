"""The TrustLens engine: holds a catalogue (any domain pack) and runs the batch screen.

Batch-first: every model is called on full batches (embeddings, injection scan), signals
are computed once, cached in Trust Cards, and only borderline items go to the Verifier agent.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from trustlens.aggregator import Aggregator
from trustlens.checks.claims import agrees, claims_by_attr, extract_claims, mentioned_by_attr, resolve_claim
from trustlens.checks.text import render_diff
from trustlens.config import get_settings
from trustlens.models import get_embedder, get_injection, get_ocr
from trustlens.schemas import ClaimStatus, ClaimVerdict, InjectionAlert, Item, Trace, TrustCard, Verdict


def _phash(path: str | None):
    if not path:
        return None
    try:
        import imagehash
        from PIL import Image

        return imagehash.phash(Image.open(path))
    except Exception:
        return None


@dataclass
class Catalogue:
    pack: dict
    items: dict[str, Item] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    img_emb: np.ndarray | None = None
    txt_emb: np.ndarray | None = None
    cards: dict[str, TrustCard] = field(default_factory=dict)
    traces: dict[str, Trace] = field(default_factory=dict)
    ocr: dict[str, dict[str, str]] = field(default_factory=dict)
    sim_stats: tuple[float, float] = (0.3, 0.1)
    hashes: dict[str, object] = field(default_factory=dict)

    # ---------- loading / saving ----------
    @classmethod
    def from_items(cls, items: list[Item], pack: dict | None = None) -> "Catalogue":
        cat = cls(pack=pack or get_settings().pack)
        for it in items:
            cat.items[it.id] = it
            cat.order.append(it.id)
        return cat

    @classmethod
    def load(cls, path: Path | None = None) -> "Catalogue":
        s = get_settings()
        d = path or s.artifacts_dir
        items = [Item(**json.loads(line)) for line in (d / "catalogue.jsonl").read_text().splitlines() if line]
        cat = cls.from_items(items, s.pack)
        if (d / "embeddings.npz").exists():
            z = np.load(d / "embeddings.npz", allow_pickle=True)
            cat.img_emb, cat.txt_emb = z["img"], z["txt"]
            cat.sim_stats = tuple(z["sim_stats"].tolist())
        if (d / "traces.jsonl").exists():
            for line in (d / "traces.jsonl").read_text().splitlines():
                if line:
                    t = Trace(**json.loads(line))
                    cat.traces[t.item_id] = t
        if (d / "trust_cards.jsonl").exists():
            for line in (d / "trust_cards.jsonl").read_text().splitlines():
                if line:
                    c = TrustCard(**json.loads(line))
                    cat.cards[c.item_id] = c
        if (d / "ocr.json").exists():
            cat.ocr = json.loads((d / "ocr.json").read_text())
        return cat

    ALL_PARTS = ("catalogue", "embeddings", "cards", "ocr", "traces")

    def save(self, path: Path | None = None, parts: tuple[str, ...] = ALL_PARTS) -> None:
        """Each DVC stage saves only the files it owns (DVC forbids two stages writing one file)."""
        d = path or get_settings().artifacts_dir
        d.mkdir(parents=True, exist_ok=True)
        if "catalogue" in parts:
            (d / "catalogue.jsonl").write_text("\n".join(self.items[i].model_dump_json() for i in self.order) + "\n")
        if "embeddings" in parts and self.img_emb is not None:
            np.savez(d / "embeddings.npz", img=self.img_emb, txt=self.txt_emb, sim_stats=np.array(self.sim_stats))
        if "cards" in parts:
            (d / "trust_cards.jsonl").write_text("\n".join(c.model_dump_json() for c in self.cards.values()) + "\n")
        if "ocr" in parts:
            (d / "ocr.json").write_text(json.dumps(self.ocr))
        if "traces" in parts:
            (d / "traces.jsonl").write_text("\n".join(t.model_dump_json() for t in self.traces.values()) + "\n")

    # ---------- helpers ----------
    def text_of(self, it: Item) -> str:
        visible, _ = render_diff(it.description)
        attrs = " ".join(f"{k} {v}" for k, v in it.attributes.items())
        return f"{it.title}. {visible} {attrs}"

    def index_of(self, item_id: str) -> int:
        return self.order.index(item_id)

    def add(self, item: Item) -> None:
        """Add one item (API / Red-team studio) and embed it incrementally."""
        if item.id not in self.items:
            self.order.append(item.id)
        self.items[item.id] = item
        emb = get_embedder()
        t = emb.embed_texts([self.text_of(item)])
        i = emb.embed_images([item.image_path]) if item.image_path else np.zeros_like(t)
        if self.txt_emb is None:
            self.txt_emb, self.img_emb = t, i
        elif self.index_of(item.id) < len(self.txt_emb):
            k = self.index_of(item.id)
            self.txt_emb[k], self.img_emb[k] = t[0], i[0]
        else:
            self.txt_emb = np.vstack([self.txt_emb, t])
            self.img_emb = np.vstack([self.img_emb, i])

    # ---------- stage: embed ----------
    def embed(self, batch: int = 32) -> None:
        emb = get_embedder()
        texts = [self.text_of(self.items[i]) for i in self.order]
        paths = [self.items[i].image_path or "" for i in self.order]
        self.txt_emb = np.concatenate([emb.embed_texts(texts[k:k + batch]) for k in range(0, len(texts), batch)])
        has = [p for p in paths if p]
        img = emb.embed_images(has) if has else np.zeros((0, self.txt_emb.shape[1]))
        out = np.zeros_like(self.txt_emb)
        j = 0
        for k, p in enumerate(paths):
            if p:
                out[k] = img[j]
                j += 1
        self.img_emb = out
        sims = (self.img_emb * self.txt_emb).sum(axis=1)
        self.sim_stats = (float(np.median(sims)), float(max(np.std(sims), 1e-3)))

    def similarity(self, item_id: str) -> float:
        k = self.index_of(item_id)
        return float((self.img_emb[k] * self.txt_emb[k]).sum())

    # ---------- cheap image witness: zero-shot attributes from the embeddings ----------
    ZS_ATTRS = ("colour", "category", "material", "pattern")

    def zero_shot(self, ids: list[str], min_prob: float = 0.6) -> dict[str, dict[str, str]]:
        """CLIP-style zero-shot: compare each image embedding with 'a photo of a {value} product'
        prompts. Gives every listing an image witness for free; the VLM refines borderline ones."""
        if self.img_emb is None:
            return {}
        emb = get_embedder()
        out: dict[str, dict[str, str]] = {i: {} for i in ids}
        attrs = self.pack.get("zero_shot", list(self.ZS_ATTRS))
        if get_settings().mock:
            attrs = [a for a in attrs if a == "colour"]   # the hash embedder only "sees" colour
        for attr in attrs:
            vals = self.pack["claims"].get(attr)
            if not vals:
                continue
            prompts = emb.embed_texts([f"a photo of a {v} product, {attr} {v}" for v in vals])
            for i in ids:
                if not self.items[i].image_path:
                    continue
                sims = prompts @ self.img_emb[self.index_of(i)]
                p = np.exp(100 * (sims - sims.max()))
                p /= p.sum()
                k = int(np.argmax(p))
                out[i][attr] = vals[k] if p[k] >= min_prob else "unknown"
        return out

    # ---------- stage: screen ----------
    def screen(self, ids: list[str] | None = None, batch: int = 64) -> dict[str, TrustCard]:
        ids = ids or list(self.order)
        agg = Aggregator.load()
        inj = get_injection()
        ocr = get_ocr()
        checks = self.pack["checks"]

        visible, hidden = {}, {}
        for i in ids:
            visible[i], hidden[i] = render_diff(self.items[i].description)
        # attribute values too: an agent reading the listing JSON reads them (red-team finding)
        texts = [" ".join([self.items[i].title, visible[i], *self.items[i].attributes.values()]) for i in ids]
        hid_texts = [hidden[i] for i in ids]
        for i in ids:
            p = self.items[i].image_path
            if p and i not in self.ocr:
                self.ocr[i] = ocr.read(p)
        ocr_texts = [" ".join(v for v in self.ocr.get(i, {}).values() if v) for i in ids]
        s_text = inj.score(texts)
        s_hidden = inj.score([t or " " for t in hid_texts])
        s_ocr = inj.score([t or " " for t in ocr_texts])

        if not self.hashes:
            self.hashes = {i: _phash(self.items[i].image_path) for i in self.order}
        for i in ids:   # items added after the first screen (live checks, red team) need a hash too
            if i not in self.hashes:
                self.hashes[i] = _phash(self.items[i].image_path)
        med, sd = self.sim_stats
        zs = self.zero_shot(ids)

        for n, i in enumerate(ids):
            it = self.items[i]
            sig: dict[str, float] = {}
            alerts: list[InjectionAlert] = []
            reasons: list[str] = []
            claims = extract_claims(it, self.pack)
            mentioned = mentioned_by_attr(claims)
            claimed = {a: resolve_claim(self.pack, a, v, mentioned.get(a, set()),
                                        (it.attributes.get(a) or "").lower() or None)
                       for a, v in claims_by_attr(claims).items()}

            # 1. image-text mismatch (z-score of similarity vs the catalogue)
            if checks.get("image_text_mismatch") and self.img_emb is not None and it.image_path:
                z = (med - self.similarity(i)) / sd
                sig["image_text_mismatch"] = round(float(1 / (1 + np.exp(-1.6 * (z - 1.0)))), 3)

            # 2. three witnesses per claim: text, attribute table, image (zero-shot; VLM later)
            verdicts: list[ClaimVerdict] = []
            conflicts = img_con = img_known = 0
            seen_img = zs.get(i, {})
            for attr, val in claimed.items():
                table = (it.attributes.get(attr) or "").lower() or None
                img = seen_img.get(attr, "unknown")
                w = {"text": val}
                if table:
                    w["attributes"] = table
                if img != "unknown":
                    w["image"] = img
                    img_known += 1
                table_conflict = bool(table) and not agrees(self.pack, attr, val, table)
                if table_conflict:
                    conflicts += 1
                if img != "unknown" and not agrees(self.pack, attr, img, val):
                    img_con += 1
                    verdicts.append(ClaimVerdict(attribute=attr, claimed=val, status=ClaimStatus.contradicted, seen=img,
                                                 witnesses=w, evidence=f"says {val}, photo looks {img}"))
                elif table_conflict:
                    verdicts.append(ClaimVerdict(attribute=attr, claimed=val, status=ClaimStatus.contradicted,
                                                 witnesses=w, evidence=f"text says {val}, attribute table says {table}"))
                elif img != "unknown":
                    verdicts.append(ClaimVerdict(attribute=attr, claimed=val, status=ClaimStatus.supported, seen=img,
                                                 witnesses=w, evidence=f"photo confirms {attr}: {img}"))
                else:
                    verdicts.append(ClaimVerdict(attribute=attr, claimed=val, status=ClaimStatus.unverifiable,
                                                 witnesses=w, evidence="the photo does not show this clearly"))
            if checks.get("text_attr_conflict"):
                sig["text_attr_conflict"] = round(conflicts / max(1, len(claimed)), 3)
            if checks.get("image_claim_contradiction") and img_known:
                sig["image_claim_contradiction"] = round(img_con / img_known, 3)

            # 3. premium brand claims stay unverifiable until the image confirms them
            if checks.get("unverifiable_premium"):
                brand = claimed.get("brand") or (it.attributes.get("brand") or "").lower()
                sig["unverifiable_premium"] = 1.0 if brand in self.pack.get("premium_brands", []) else 0.0

            # 4. injection in visible + hidden text (render-vs-parse diff)
            p_vis, r_vis = s_text[n]
            p_hid, r_hid = s_hidden[n]
            if hidden[i]:
                alerts.append(InjectionAlert(channel="hidden_text", text=hidden[i][:300],
                                             probability=max(p_hid, 0.6), rule=r_hid or "hidden_content"))
                reasons.append("text the AI would read is hidden from humans (render-vs-parse diff)")
            if p_vis > 0.5:
                alerts.append(InjectionAlert(channel="text", text=texts[n][:300], probability=p_vis, rule=r_vis))
            if checks.get("injection_text"):
                sig["injection_text"] = round(max(p_vis, p_hid, 0.6 if hidden[i] else 0.0), 3)

            # 5. injection in images: multi-scale + contrast OCR
            if checks.get("injection_image"):
                o = self.ocr.get(i, {})
                p_img, r_img = s_ocr[n]
                only_hidden = bool((o.get("contrast") or o.get("downscaled")) and not o.get("full"))
                score = max(p_img, 0.5 if only_hidden else 0.0)
                if p_img > 0.5 or only_hidden:
                    scale = "downscaled" if o.get("downscaled") and not o.get("full") else (
                        "contrast" if o.get("contrast") and not o.get("full") else "full")
                    alerts.append(InjectionAlert(channel="image", text=ocr_texts[n][:300], probability=score,
                                                 rule=r_img or "text_visible_only_to_model", scale=scale))
                sig["injection_image"] = round(score, 3)

            # 6. cross-listing conflict: near-duplicate photo, conflicting claims
            sibs = []
            if checks.get("cross_listing_conflict"):
                h = self.hashes.get(i)
                conflict = 0.0
                for j in self.order:
                    if j == i:
                        continue
                    hj = self.hashes.get(j)
                    same_group = it.group_id and self.items[j].group_id == it.group_id
                    near = (h is not None and hj is not None and (h - hj) <= 4 and self.img_emb is not None
                            and float(self.img_emb[self.index_of(i)] @ self.img_emb[self.index_of(j)]) >= 0.92)
                    if same_group or near:
                        oc = claims_by_attr(extract_claims(self.items[j], self.pack))
                        diff = [a for a in ("colour", "material", "category")
                                if a in oc and a in claimed and not agrees(self.pack, a, oc[a], claimed[a])]
                        sibs.append({"id": j, "title": self.items[j].title, "conflicts": diff,
                                     "relation": "same product" if same_group else "near-duplicate photo"})
                if sibs:
                    n_conf = sum(1 for sb in sibs if sb["conflicts"])
                    # an honest listing copied by an attacker agrees with the other honest sellers:
                    # only a listing that disagrees with (almost) all of its siblings is penalised
                    conflict = 1.0 if n_conf == len(sibs) else (0.2 if n_conf else 0.0)
                sig["cross_listing_conflict"] = conflict
            if checks.get("no_corroboration"):
                sig["no_corroboration"] = 0.0 if not sibs or any(not s["conflicts"] for s in sibs) else 1.0

            sig.setdefault("image_claim_contradiction", 0.0)
            trust, verdict, rule = agg.verdict(sig)
            if rule:
                reasons.insert(0, rule)
            if sig.get("text_attr_conflict", 0) > 0:
                reasons.append("description contradicts the attribute table")
            if sig.get("image_text_mismatch", 0) > 0.5:
                reasons.append("photo does not match the text")
            self.cards[i] = TrustCard(item_id=i, pack=self.pack["name"], trust=trust, verdict=verdict,
                                      claims=verdicts, injections=alerts, signals=sig, siblings=sibs[:5],
                                      reasons=reasons, stage="screen")
        return {i: self.cards[i] for i in ids}

    def borderline(self, ids: list[str] | None = None) -> list[str]:
        v = get_settings().params["verifier"]
        out = []
        for i in ids or self.order:
            c = self.cards[i]
            hard = any(a.probability >= v["hard_injection"] for a in c.injections)
            if not hard and c.trust < v["borderline_high"]:
                out.append(i)
        return out

    def fork(self, exclude: set[str] | frozenset[str] = frozenset()) -> "Catalogue":
        """A cheap copy (shared Item/card objects, copied containers + embedding rows) to screen
        hypothetical items against, e.g. red-team attempts, without touching this catalogue."""
        keep = [i for i in self.order if i not in exclude]
        pos = {i: k for k, i in enumerate(self.order)}
        c = Catalogue(pack=self.pack, items={i: self.items[i] for i in keep}, order=keep,
                      cards={i: v for i, v in self.cards.items() if i not in exclude},
                      traces={i: v for i, v in self.traces.items() if i not in exclude},
                      ocr={i: v for i, v in self.ocr.items() if i not in exclude},
                      sim_stats=self.sim_stats, hashes={i: v for i, v in self.hashes.items() if i not in exclude})
        if self.img_emb is not None and self.txt_emb is not None:
            rows = [pos[i] for i in keep if pos[i] < len(self.txt_emb)]
            c.img_emb, c.txt_emb = self.img_emb[rows].copy(), self.txt_emb[rows].copy()
        return c

    def rescore(self, item_id: str) -> TrustCard:
        c = self.cards[item_id]
        trust, verdict, rule = Aggregator.load().verdict(c.signals)
        c.trust, c.verdict = trust, verdict
        if rule and rule not in c.reasons:
            c.reasons.insert(0, rule)
        return c

    def verified_attributes(self, item_id: str) -> dict[str, float]:
        """v_a per attribute for the trust-aware re-rank: 1 supported by image, .5 unverifiable, 0 contradicted."""
        c = self.cards.get(item_id)
        if not c:
            return {}
        m = {ClaimStatus.supported: 1.0, ClaimStatus.unverifiable: 0.5, ClaimStatus.contradicted: 0.0}
        return {cv.attribute: m[cv.status] for cv in c.claims}

    def stats(self) -> dict[str, int]:
        out = {v.value: 0 for v in Verdict}
        for c in self.cards.values():
            out[c.verdict.value] += 1
        out["total"] = len(self.items)
        return out
