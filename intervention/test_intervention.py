"""Offline regression tests run during install. No server or GPU needed."""

import sys
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps, ImageChops

sys.path.insert(0, str(Path.cwd()))
from understudy2.costumes.ai_worker import (
    build_prompt,
    select_references,
    apply_adapter,
)
from understudy2.costumes.direction import compose, structural_draft, atlas_image
from understudy2.costumes.takes import Archive, read
from understudy2.costumes.guard import describe_style, diagnose
from understudy2.costumes import rehearsal, benchmark


def graph():
    nodes = {
        "4": dict(class_type="CLIPTextEncode", inputs={"text": "old"}),
        "54": dict(class_type="LoadImage", inputs={"image": "old.png"}),
        "17": dict(
            class_type="ReferenceMultiLatent",
            inputs={
                "positive": ["4", 0],
                "images.image0": ["54", 0],
                "images.image1": ["90", 0],
            },
        ),
        "7": dict(
            class_type="KSampler",
            inputs={
                "steps": 20,
                "seed": 42,
                "model": ["59", 0],
                "positive": ["17", 0],
                "negative": ["17", 1],
                "latent_image": ["17", 2],
            },
        ),
        "8": dict(class_type="VAEDecode", inputs={"samples": ["7", 0]}),
        "9": dict(class_type="SaveImage", inputs={"images": ["8", 0]}),
        "90": dict(class_type="LoadImage", inputs={"image": "oldguide.png"}),
        "59": dict(class_type="UNETLoader", inputs={}),
    }
    return nodes


def pattern():
    im = Image.new("RGB", (128, 128), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((4, 5, 64, 90), fill="black")
    d.ellipse((76, 57, 118, 114), fill="navy")
    return im


def meta(**extra):
    return dict(
        style="Test",
        mode="Artistic",
        threshold=128,
        seed=171,
        base=1,
        prompt="redraw",
        notes="",
        custom=False,
        freedom="Illustrative",
        identity="Strict",
        **extra
    )


class Intervention(unittest.TestCase):
    def test_graph_strips_stale_images_and_keeps_source(self):
        original = graph()
        result = build_prompt(original, "new.png", [], "new prompt", "prefix")
        self.assertEqual(result["54"]["inputs"]["image"], "new.png")
        self.assertNotIn("90", result)
        self.assertNotIn("images.image1", result["17"]["inputs"])
        self.assertIn("90", original)
        result = build_prompt(
            original, "new.png", ["draft.png"], "draft prompt", "prefix"
        )
        self.assertEqual(result["17"]["inputs"]["images.image0"], ["54", 0])
        ref = result["17"]["inputs"]["images.image1"][0]
        self.assertEqual(result[ref]["inputs"]["image"], "draft.png")

    def test_wrong_graph_rejected(self):
        for key in ("positive", "negative", "latent_image"):
            g = graph()
            g["7"]["inputs"][key] = ["99", 0]
            with self.assertRaises(ValueError):
                build_prompt(g, "new.png", [], "go", "test")
        g = graph()
        g["9"]["inputs"]["images"] = ["54", 0]
        with self.assertRaises(ValueError):
            build_prompt(g, "new.png", [], "go", "test")

    def test_reference_role_validation(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            src = root / "source.png"
            ref = root / "guide.png"
            pattern().save(src)
            pattern().save(ref)
            for role in ("none", "text_style"):
                self.assertEqual(select_references({"guide_role": role}, src), [])
                with self.assertRaises(ValueError):
                    select_references(
                        {"guide_role": role, "references": [str(ref)]}, src
                    )
            for role in ("draft", "full_style", "refinement"):
                self.assertEqual(
                    select_references(
                        {"guide_role": role, "references": [str(ref)]}, src
                    ),
                    [ref],
                )
                with self.assertRaises(ValueError):
                    select_references(
                        {"guide_role": role, "references": [str(src)]}, src
                    )
            with self.assertRaises(ValueError):
                select_references(
                    {
                        "guide_role": "full_style",
                        "stage": "draft",
                        "references": [str(ref)],
                    },
                    src,
                )

    def test_prompt_and_text_guide(self):
        guide = atlas_image(1)
        text = describe_style(guide, "Artistic")
        self.assertIn("palette accents", text)
        self.assertNotIn("palette accents", describe_style(guide, "Stencil"))
        for n in list(range(1, 58)) + list(range(-57, 0)):
            for mode in ("Artistic", "Stencil"):
                prompt = compose(n, mode, guide_description=text)
                self.assertNotIn("Image 2", prompt)
                self.assertIn("sole authority", prompt)
                self.assertIn(text, prompt)
                self.assertEqual("hand-engraving" in prompt, mode == "Stencil")
        self.assertIn("preliminary illustration", structural_draft())
        self.assertIn(
            "when it disagrees, follow image 1", compose(1, "Artistic", draft=True)
        )
        self.assertIn("separate style example", compose(1, "Artistic", reference=True))

    def test_copy_guard(self):
        guide = pattern()
        src = ImageOps.mirror(guide)
        art = guide.resize((256, 256))
        blocked = diagnose(src, art, guide, "full_style")
        self.assertTrue(blocked["blocked"])
        self.assertFalse(diagnose(src, art, guide, "text_style")["blocked"])
        self.assertFalse(diagnose(src, art, guide, "draft")["blocked"])
        self.assertFalse(diagnose(src, src, guide, "full_style")["blocked"])
        self.assertTrue(diagnose(src, Image.new("RGB", src.size, "white"))["blocked"])
        # Even if thresholding alters the finished image, catch a duplicated raw guide.
        self.assertTrue(diagnose(src, src, guide, "full_style", raw=guide)["blocked"])

    def test_approval_and_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            guide = pattern()
            src = ImageOps.mirror(guide)
            archive = Archive(home, src)
            bad, _ = archive.add(
                src, guide, guide, meta(guide_role="full_style", stage="final")
            )
            draft, _ = archive.add(
                src, src, None, meta(guide_role="none", stage="draft")
            )
            good, data = archive.add(
                src,
                src,
                guide,
                meta(
                    guide_role="text_style",
                    stage="final",
                    comparison="bench",
                    trial="B",
                ),
            )
            for p in (bad, draft):
                with self.assertRaises(ValueError):
                    rehearsal.review(p, "Approved", "General", "", "", False)
                # Legacy reviews are rechecked on export, not blindly trusted.
                (p / "review.json").write_text(json.dumps({"decision": "Approved"}))
            rehearsal.review(good, "Approved", "General", "", "checked", True)
            rows, stats = rehearsal.collect(home)
            self.assertEqual([r["take"] for r in rows], [data["id"]])
            self.assertEqual(stats["skipped"], 2)
            self.assertEqual(rows[0]["split"], "benchmark")
            dest = home / "ledger.csv"
            self.assertEqual(benchmark.export_csv(home, dest), 3)
            ledger = list(benchmark.records(home))
            self.assertEqual(len(ledger), 3)
            self.assertTrue(next(x for x in ledger if x["take"] == bad.name)["blocked"])
            self.assertEqual(
                next(x for x in ledger if x["take"] == good.name)["comparison"], "bench"
            )

    def test_adapter_not_mutated(self):
        g = graph()
        out = apply_adapter(g, "demo.safetensors", 0.65, ["demo.safetensors"])
        self.assertEqual(g["7"]["inputs"]["model"], ["59", 0])
        self.assertNotEqual(out["7"]["inputs"]["model"], ["59", 0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
