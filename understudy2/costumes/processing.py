"""The mask controls exposure, detail and the final print boundary."""

from PIL import Image, ImageOps, ImageEnhance, ImageFilter, ImageChops
from .render import Engine
from dataclasses import asdict
from pathlib import Path
import json, os, tempfile
import re
from zipfile import ZipFile
from io import BytesIO


def prepare(image, fit):
    image = image.convert("RGBA")
    alpha = image.getchannel("A")
    if alpha.getextrema() == (255, 255):
        alpha = None
    if alpha is not None and fit:
        box = alpha.point(lambda a: 255 if a >= 80 else 0).getbbox()
        if not box:
            raise ValueError(
                "Empty selection. Disable isolation or pick another image."
            )
        l, t, r, b = box
        pad = max(2, round(max(r - l, b - t) * 0.065))
        image = image.crop((l - pad, t - pad, r + pad, b + pad))
    image.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
    mask = image.getchannel("A") if alpha is not None else None
    rgb = image.convert("RGB")
    # Measure only solid subject pixels. Keep color balance when lifting shadows.
    y = rgb.convert("L")
    hist = y.histogram(
        mask.point(lambda a: 255 if a > 160 else 0) if mask is not None else None
    )

    def quantile(p):
        remaining = sum(hist) * p
        for i, n in enumerate(hist):
            remaining -= n
            if remaining <= 0:
                return i
        return 255

    lo, mid, hi = quantile(0.02), quantile(0.50), quantile(0.98)
    if hi - lo > 16:
        stretch = min(1.65, 220 / (hi - lo))
        lift = max(-22, min(35, (135 - mid) * 0.42))
        lut = [round((v - mid) * stretch + mid + lift) for v in range(256)]
        rgb = Image.blend(rgb, rgb.point(lut * 3), 0.65)
    if mask is not None:
        rgb = Image.composite(rgb, Image.new("RGB", rgb.size, "white"), mask)
    return rgb, mask


class Session:
    def __init__(self, source, fit=True):
        self.rgb, self.mask = prepare(source, fit)
        self.engine = Engine(self.rgb)
        self.last = None

    def close(self):
        self.engine.close()

    def render(self, r, small=False):
        key = (r.base, small)
        if self.last != key:
            self.raw = self.engine.draw(r.base, 320 if small else 2000)
            self.last = key
        im = self.raw
        mask = self.mask
        if mask is not None and mask.size != im.size:
            mask = mask.resize(im.size, Image.Resampling.LANCZOS)
        mono = r.mode == "Stencil"
        if mono:
            # Retain transitions in the source even when an illustrated look fills the shadows.
            src = self.rgb.convert("L").resize(im.size)
            radius = max(1, min(im.size) / 75)
            local = src.filter(ImageFilter.GaussianBlur(radius))
            relief = ImageChops.subtract(local, src)
            value = im.convert("L")
            if r.base > 0:
                value = Image.blend(value, src, r.detail * 0.003)
                value = ImageChops.subtract(
                    value, relief.point(lambda v: v * r.detail * 0.04)
                )
            else:
                # Give the binary plates adjustable edge fill without re-coloring the design.
                value = value.filter(ImageFilter.GaussianBlur(0.4))
                if r.detail > 45:
                    value = ImageChops.subtract(
                        value, relief.point(lambda v: v * (r.detail - 45) * 0.065)
                    )
            value = value.point(
                lambda v: 0 if (v - 128) * r.contrast / 100 + 128 < r.ink else 255
            )
            if r.weight:
                value = value.filter(
                    (ImageFilter.MinFilter if r.weight > 0 else ImageFilter.MaxFilter)(
                        1 + 2 * abs(r.weight)
                    )
                )
            if mask is not None:
                solid = mask.point(lambda v: 255 if v >= 115 else 0)
                value = Image.composite(value, Image.new("L", value.size, 255), solid)
                if r.detail >= 50:
                    rim = ImageChops.subtract(
                        solid, solid.filter(ImageFilter.MinFilter(3))
                    )
                    value = ImageChops.subtract(value, rim)
            im = value.convert("RGB")
        else:
            im = ImageEnhance.Contrast(im).enhance(r.contrast / 100)
            if r.detail:
                im = im.filter(
                    ImageFilter.UnsharpMask(max(1, min(im.size) / 360), r.detail * 2, 4)
                )
            if mask is not None:
                im = Image.composite(im, Image.new("RGB", im.size, "white"), mask)
        return ImageOps.invert(im) if r.inverse else im


def export(session, recipes, path, progress, cancel):
    with tempfile.NamedTemporaryFile(dir=Path(path).parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        with ZipFile(tmp, "w") as out:
            for n, r in enumerate(recipes, 1):
                if cancel.is_set():
                    return "Canceled"
                name = re.sub(r"[^\w -]", "_", r.name)
                stream = BytesIO()
                session.render(r).save(stream, "PNG", compress_level=2)
                out.writestr(f"{n:03}-{name}.png", stream.getvalue())
                progress(n)
            out.writestr(
                "recipes.json",
                json.dumps(dict(costumes=2, recipes=list(map(asdict, recipes)))),
            )
        if cancel.is_set():
            return "Canceled"
        os.replace(tmp, path)
        return "Saved " + str(path)
    finally:
        tmp.unlink(missing_ok=True)
