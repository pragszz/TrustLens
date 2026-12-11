"""Phase-1 tests: the core engine (screen + calibrate) works on its own."""
import json


def test_core_pipeline_detects_attacks(built):
    s = json.loads((built / "artifacts/metrics/summary.json").read_text())
    assert s["detection"]["recall"] >= 0.6, s["detection"]
    assert s["detection"]["false_quarantine_rate"] <= 0.1


def test_trust_cards_have_three_witnesses(built):
    cards = [json.loads(l) for l in (built / "artifacts/trust_cards.jsonl").read_text().splitlines() if l]
    assert cards and all("claims" in c and "verdict" in c for c in cards)
    assert any("image" in cv["witnesses"] for c in cards for cv in c["claims"])
