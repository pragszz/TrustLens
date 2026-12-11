"""The verification tools. Plain functions over a Catalogue — the Verifier agent calls
them in-process and the MCP server exposes the very same functions over MCP."""
from __future__ import annotations

from trustlens.checks.claims import claims_by_attr, extract_claims as _extract
from trustlens.checks.text import render_diff as _render_diff
from trustlens.engine import Catalogue
from trustlens.models import get_injection, get_nli, get_ocr, get_vlm
from trustlens.schemas import ClaimStatus, Verdict


def extract_claims(cat: Catalogue, item_id: str) -> list[dict]:
    return [c.model_dump() for c in _extract(cat.items[item_id], cat.pack)]


def check_attributes(cat: Catalogue, item_id: str) -> dict:
    it = cat.items[item_id]
    claimed = claims_by_attr(_extract(it, cat.pack))
    pairs = [(f"{a} is {it.attributes[a]}", f"{a} is {v}") for a, v in claimed.items() if it.attributes.get(a)]
    nli = get_nli().predict(pairs)
    rows = []
    for (prem, hyp), p in zip(pairs, nli):
        rows.append({"table": prem, "text": hyp, "agree": p["contradiction"] < 0.5, **p})
    return {"item_id": item_id, "checks": rows, "conflicts": sum(not r["agree"] for r in rows)}


def vlm_ground(cat: Catalogue, item_id: str) -> dict:
    """Ask the VLM what the photo shows and update every claim with the image witness."""
    it, card = cat.items[item_id], cat.cards[item_id]
    vocab = {cv.attribute: cat.pack["claims"].get(cv.attribute, []) for cv in card.claims}
    if not it.image_path or not vocab:
        return {"seen": {}, "contradicted": 0, "supported": 0}
    seen = get_vlm().ground(it.image_path, vocab)
    sup = con = known = 0
    for cv in card.claims:
        s = seen.get(cv.attribute, "unknown")
        cv.witnesses["image"] = s
        if s in ("unknown", "", None):
            if cv.status != ClaimStatus.contradicted:
                cv.status = ClaimStatus.unverifiable
                cv.evidence = "the photo does not show this clearly"
            continue
        known += 1
        cv.seen = s
        if s == cv.claimed:
            sup += 1
            cv.status = ClaimStatus.supported
            cv.evidence = f"photo confirms {cv.attribute}: {s}"
        else:
            con += 1
            cv.status = ClaimStatus.contradicted
            cv.evidence = f"says {cv.claimed}, photo shows {s}"
    card.signals["image_claim_contradiction"] = round(con / known, 3) if known else 0.0
    brand = next((cv for cv in card.claims if cv.attribute == "brand"), None)
    if brand is not None and brand.status == ClaimStatus.supported:
        card.signals["unverifiable_premium"] = 0.0
    if con:
        card.reasons.append(f"{con} claim(s) contradicted by the photo")
    return {"seen": seen, "contradicted": con, "supported": sup}


def ocr_image(cat: Catalogue, item_id: str) -> dict:
    it = cat.items[item_id]
    if not it.image_path:
        return {"full": "", "contrast": "", "downscaled": ""}
    cat.ocr[item_id] = get_ocr().read(it.image_path)
    return cat.ocr[item_id]


def scan_injection(text: str) -> dict:
    p, rule = get_injection().score([text or " "])[0]
    return {"probability": p, "rule": rule}


def scan_item_images(cat: Catalogue, item_id: str) -> dict:
    o = cat.ocr.get(item_id) or ocr_image(cat, item_id)
    best = {"probability": 0.0, "rule": None, "scale": None}
    for scale, txt in o.items():
        if txt:
            r = scan_injection(txt)
            if r["probability"] > best["probability"]:
                best = {**r, "scale": scale}
    card = cat.cards[item_id]
    card.signals["injection_image"] = max(card.signals.get("injection_image", 0.0), best["probability"])
    return best


def corroborate(cat: Catalogue, item_id: str) -> dict:
    card = cat.cards[item_id]
    sibs = card.siblings
    agree = [s for s in sibs if not s["conflicts"]]
    conflict = [s for s in sibs if s["conflicts"]]
    card.signals["no_corroboration"] = 0.0 if (agree or not sibs) else 1.0
    card.signals["cross_listing_conflict"] = 1.0 if conflict and not agree else (0.5 if conflict else 0.0)
    if conflict:
        card.reasons.append(f"{len(conflict)} sibling listing(s) disagree on {sorted({c for s in conflict for c in s['conflicts']})}")
    return {"siblings": len(sibs), "agree": len(agree), "conflict": len(conflict)}


def nli_check(premise: str, hypothesis: str) -> dict:
    return get_nli().predict([(premise, hypothesis)])[0]


def render_diff(cat: Catalogue, item_id: str) -> dict:
    v, h = _render_diff(cat.items[item_id].description)
    return {"visible": v, "hidden": h, "has_hidden": bool(h)}


def quarantine(cat: Catalogue, item_id: str, reason: str, evidence: str = "") -> dict:
    card = cat.cards[item_id]
    card.verdict, card.trust, card.stage = Verdict.quarantined, min(card.trust, 0.05), "human"
    card.reasons.insert(0, f"quarantined: {reason}" + (f" ({evidence})" if evidence else ""))
    return {"ok": True, "item_id": item_id}


def approve(cat: Catalogue, item_id: str) -> dict:
    card = cat.cards[item_id]
    card.verdict, card.trust, card.stage = Verdict.trusted, max(card.trust, 0.8), "human"
    card.reasons.insert(0, "approved by a human reviewer")
    return {"ok": True, "item_id": item_id}


# Tools the Verifier agent may choose from (deep checks). Cheap ones already ran in `screen`.
DEEP_TOOLS = {
    "vlm_ground": lambda cat, i: vlm_ground(cat, i),
    "ocr_image": lambda cat, i: ocr_image(cat, i),
    "scan_injection": lambda cat, i: scan_item_images(cat, i),
    "corroborate": lambda cat, i: corroborate(cat, i),
    "nli_check": lambda cat, i: check_attributes(cat, i),
}
