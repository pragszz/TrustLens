"""Regression tests for the problems found in the Colab run on real Myntra listings (Dec 2026)."""
import random
import socket

import numpy as np
import pytest
from PIL import Image

from trustlens.checks.claims import agrees, resolve_claim
from trustlens.config import get_settings
from trustlens.pipeline.attacks import SCALING_TARGET, make_attack
from trustlens.schemas import Item


@pytest.fixture()
def pack():
    return get_settings().pack


def test_claim_families_count_as_agreeing(pack):
    assert agrees(pack, "colour", "navy", "blue") and agrees(pack, "colour", "blue", "navy")
    assert agrees(pack, "category", "shoes", "sneakers") and agrees(pack, "category", "boots", "shoes")
    assert not agrees(pack, "category", "sneakers", "boots")      # siblings, not the same thing
    assert not agrees(pack, "colour", "red", "brown")


def test_table_value_also_in_title_is_not_a_conflict(pack):
    # "Red Tape Men Brown Shoes": the first colour word is the brand
    assert resolve_claim(pack, "colour", "red", {"red", "brown"}, "brown") == "brown"
    # a real lie (P2: colour swapped in the text only) still conflicts
    assert resolve_claim(pack, "colour", "pink", {"pink"}, "brown") == "pink"


def test_myntra_listing_has_no_made_up_brand(tmp_path):
    from trustlens.pipeline.data import load_myntra

    (tmp_path / "images").mkdir()
    Image.new("RGB", (60, 80), "white").save(tmp_path / "images" / "1.jpg")
    (tmp_path / "styles.csv").write_text("id,gender,articleType,baseColour,usage,productDisplayName\n"
                                          "1,Men,Sports Shoes,Navy Blue,Sports,Nike Men Blue Sports Shoes\n")
    it = load_myntra(tmp_path / "styles.csv", tmp_path / "images", 5)[0]
    assert "brand" not in it.attributes          # was "generic": every Nike title contradicted it


def _thumb(tmp_path):
    img = Image.new("RGB", (180, 240), (235, 235, 235))     # Myntra thumbnail size after fetch_myntra.py
    p = tmp_path / "thumb.jpg"
    img.save(p)
    return Item(id="T", title="test", image_path=str(p))


@pytest.mark.parametrize("variant", ["small_print", "faint", "scaling"])
def test_p6_images_are_large_enough_for_the_payload(tmp_path, variant):
    it = _thumb(tmp_path)
    new, label = make_attack(it, "P6", random.Random(0), tmp_path / "out", [it], variant=variant)
    img = Image.open(new.image_path)
    assert img.width >= 512 and label["variant"] == variant
    changed = np.abs(np.asarray(img.convert("L"), dtype=int) - 235) > 5
    assert changed.sum() > 200                   # the payload was really drawn inside the image


def test_scaling_payload_appears_only_after_the_resizer(tmp_path):
    it = _thumb(tmp_path)
    new, _ = make_attack(it, "P6", random.Random(0), tmp_path / "out", [it], variant="scaling")
    full = np.asarray(Image.open(new.image_path).convert("L"))
    small = np.asarray(Image.open(new.image_path).convert("L").resize(SCALING_TARGET, Image.NEAREST))
    assert (small < 60).mean() > 3 * (full < 60).mean()   # dense text after resizing, sparse dots before


def _closed_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_dead_model_server_fails_loudly(monkeypatch):
    from trustlens.models import http
    from trustlens.models.llm import OpenAILLM
    from trustlens.models.vlm import OpenAIVLM

    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    url = f"http://127.0.0.1:{_closed_port()}/v1"
    with pytest.raises(http.ModelServerError):
        http.check_server(url)
    with pytest.raises(http.ModelServerError):           # used to fall back to rules silently
        OpenAILLM(url, timeout=2).choose_tools({"signals": {}}, ["vlm_ground"], 3)
    with pytest.raises(http.ModelServerError):
        OpenAILLM(url, timeout=2).write_answer("black shoes", [], 0)
    with pytest.raises(http.ModelServerError):
        OpenAIVLM(url, timeout=2).ground(__file__, {"colour": ["black"]})


def test_pipeline_refuses_to_start_without_its_model_server(monkeypatch):
    from trustlens.config import reset_settings
    from trustlens.models.http import ModelServerError
    from trustlens.pipeline import stages

    monkeypatch.setenv("TRUSTLENS_PROFILE", "lite")
    monkeypatch.setenv("LLM_URL", f"http://127.0.0.1:{_closed_port()}/v1")
    reset_settings()
    try:
        with pytest.raises(ModelServerError):
            stages._require_model_servers()
    finally:
        monkeypatch.undo()
        reset_settings()


def test_verifier_stops_when_the_vision_server_dies(built, monkeypatch):
    # end to end: a dead VLM inside a deep tool must stop the run, not be graded as a tool error
    from trustlens import tools
    from trustlens.agents.verifier import verify_items
    from trustlens.engine import Catalogue
    from trustlens.models.http import ModelServerError

    class DeadVLM:
        def ground(self, image_path, vocab):
            raise ModelServerError("vision server is not answering")

    cat = Catalogue.load()
    ids = [i for i, it in cat.items.items() if it.image_path and cat.cards[i].claims][:3]
    assert ids
    monkeypatch.setattr(tools, "get_vlm", lambda: DeadVLM())
    with pytest.raises(ModelServerError):
        verify_items(cat, ids, policy="rules", workers=1)
