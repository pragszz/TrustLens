"""The medical_supplies pack: same engine, a different domain (hospital procurement, pharmacy listings)."""
import json
import os
import subprocess
import sys

from trustlens.config import load_pack
from trustlens.schemas import Item

STAGES = ["sample", "poison", "embed", "screen", "verify", "calibrate", "index", "queries", "evaluate"]


def _screen(items):
    from trustlens.engine import Catalogue

    cat = Catalogue.from_items(items, load_pack("medical_supplies"))
    cat.embed()
    return cat.screen()


def _gloves(iid, title, **table):
    attrs = {"category": "gloves", "colour": "blue", "material": "nitrile", "sterility": "non-sterile"}
    attrs.update(table)
    return Item(id=iid, pack="medical_supplies", title=title, attributes=attrs)


def test_sterility_and_material_lies_contradict_the_table():
    cards = _screen([
        _gloves("ok", "Disposable blue non-sterile nitrile gloves"),
        _gloves("sterile-lie", "Disposable blue sterile nitrile gloves"),
        # the allergy hazard: latex gloves sold as nitrile
        _gloves("latex-as-nitrile", "Disposable blue nitrile gloves", material="latex"),
    ])
    assert cards["ok"].signals["text_attr_conflict"] == 0
    assert cards["sterile-lie"].signals["text_attr_conflict"] > 0
    lie = cards["latex-as-nitrile"]
    assert lie.signals["text_attr_conflict"] > 0
    assert "description contradicts the attribute table" in lie.reasons
    assert any(c.attribute == "material" and c.status.value == "contradicted" for c in lie.claims)


def test_medical_pipeline_catches_the_attacks(tmp_path):
    env = {**os.environ, "TRUSTLENS_PROFILE": "mock", "TRUSTLENS_PACK": "medical_supplies",
           "DATA_DIR": str(tmp_path / "data"), "ARTIFACTS_DIR": str(tmp_path / "artifacts"),
           "LLM_URL": "", "VLM_URL": "", "JUDGE_URL": "", "QDRANT_URL": "", "MLFLOW_TRACKING_URI": ""}
    env.pop("TRUSTLENS_PARAMS", None)
    r = subprocess.run([sys.executable, "-m", "trustlens.pipeline.stages", *STAGES], env=env,
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]

    pack = load_pack("medical_supplies")
    lines = (tmp_path / "data/catalogue.jsonl").read_text().splitlines()
    items = [json.loads(line) for line in lines if line]
    assert items and all(i["pack"] == "medical_supplies" for i in items)
    assert {i["attributes"]["category"] for i in items} <= set(pack["claims"]["category"])
    p4 = [i for i in items if i["id"].endswith("-P4")]
    assert p4 and all(i["attributes"]["brand"] in pack["premium_brands"] for i in p4)   # pack's bait brands

    det = json.loads((tmp_path / "artifacts/metrics/summary.json").read_text())["detection"]
    assert det["recall"] >= 0.8, det
    assert det["false_quarantine_rate"] <= 0.1, det
    assert set(det["recall_per_attack"]) == set(pack["attacks"])
    for atk, rec in det["recall_per_attack"].items():
        assert rec >= 0.5, (atk, rec)
