import sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from PIL import Image
from understudy2.costumes.designer import Designer
from understudy2.costumes.direction import (
    compose,
    atlas_image,
    atlas_id,
    STUDIES,
    PLATES,
)
from understudy2.costumes.takes import Archive, read
from understudy2.costumes.wardrobe import builtins
from understudy2.costumes.ai_worker import build_prompt

assert len(set(STUDIES + PLATES)) == 114
assert "stencil plates" in PLATES[44] and "iris" in PLATES[50]
assert atlas_id(-51) == 1 and atlas_id(-56) == 48
styles = builtins()
assert len(styles) == 114
for key in styles:
    i = int(key)
    assert 1 <= atlas_id(i) <= 57
    for mode in ["Stencil", "Artistic"]:
        msg = compose(i, mode, "Test note", True)
        assert (
            "Test note" in msg
            and "image 2" in msg
            and ("hand-engraving" in msg) == (mode == "Stencil")
        )
assert atlas_image(57).size == (384, 384)
graph = {
    k: {"class_type": v, "inputs": {}}
    for k, v in [
        ("4", "CLIPTextEncode"),
        ("54", "LoadImage"),
        ("17", "ReferenceMultiLatent"),
        ("7", "KSampler"),
        ("9", "SaveImage"),
        ("90", "LoadImage"),
    ]
}
graph["7"]["inputs"]["steps"] = 20
graph["17"]["inputs"] = {"images.image0": ["54", 0], "images.image1": ["90", 0]}
out = build_prompt(graph, "source.png", ["prior.png"], "correct", "test")
assert out["54"]["inputs"]["image"] == "source.png" and "90" not in out
assert out[out["17"]["inputs"]["images.image1"][0]]["inputs"]["image"] == "prior.png"
with tempfile.TemporaryDirectory() as t:
    im = Image.linear_gradient("L").convert("RGB")
    a = Archive(t, im)
    path, data = a.add(
        im,
        im,
        None,
        dict(
            style="A",
            seed=1,
            prompt="test",
            mode="Stencil",
            threshold=128,
            base=1,
            notes="",
            identity="Strict",
            freedom="Illustrative",
            custom=False,
        ),
    )
    assert len(a.list()) == 1 and len(read(path / "art.png").getcolors()) == 2
    assert not Archive(t, Image.new("RGB", im.size)).list()
print(
    "Verified 114 recipes, 228 mode combinations, input order, local history and two-tone output."
)
