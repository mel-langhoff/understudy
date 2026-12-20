"""Understudy preview. Run alongside styles.py, after generating Banjo's lines."""
import argparse
from pathlib import Path
from tempfile import mkdtemp

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"


def render(photo, lines):
    rgba = ImageOps.exif_transpose(photo).convert("RGBA")
    box = rgba.getchannel("A").getbbox()
    if not box:
        raise ValueError("Photo is completely transparent.")
    rgba = rgba.crop(box)
    rgba.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
    mask = rgba.getchannel("A")
    subject = np.asarray(mask) >= 128
    if not subject.any():
        raise ValueError("No opaque subject found.")
    gray = rgba.convert("L")
    if lines is None:
        smooth = gray.filter(ImageFilter.GaussianBlur(3))
        ink = np.asarray(smooth, dtype=float) - np.asarray(gray) > 10
    else:
        if abs((lines.width / lines.height) / (rgba.width / rgba.height) - 1) > .05:
            raise ValueError("Use lines made from this same cropped photo.")
        ink = np.asarray(lines.convert("L").resize(rgba.size)) < 160
    # Keep the original coordinate system until the contours are aligned.
    # Ignore isolated pixels when measuring the visible portrait.
    def bounds(counts):
        indices = np.flatnonzero(counts >= max(1, counts.max() * .015))
        return indices[0], indices[-1] + 1

    x, endx = bounds(subject.sum(axis=0))
    y, endy = bounds(subject.sum(axis=1))
    padded = ImageOps.expand(Image.fromarray(subject), 4, fill=0).convert("L")
    def rim(size):
        interior = padded.filter(ImageFilter.MinFilter(size)).crop((4, 4, rgba.width+4, rgba.height+4))
        return subject & (np.asarray(interior) == 0)

    def blur(values, radius):
        img = Image.fromarray(np.round(255 * values).astype("uint8"))
        return np.asarray(img.filter(ImageFilter.GaussianBlur(radius)), dtype=float) / 255

    w = int(min(endx-x, endy-y))
    light = np.asarray(gray, dtype=float) / 255
    def tone(radius):
        return blur(light * subject, radius) / np.maximum(blur(subject, radius), .01)

    local = tone(max(2, w*.024))
    broad = tone(max(1, w*.005))
    low, high = np.percentile(broad[subject], [2, 98])
    span = max(high-low, .12)
    t = (broad-low)/span
    # Preserve small bright reflections relative to their neighborhood.
    glint = (light-local > .16*span) & (light-broad > .055*span)
    fine = (ink & ~glint) | rim(3)
    mass = (t < .39) | (local-broad > .12*span)
    bold = (mass | (blur(ink & subject, max(.8,w*.0025)) > .41))
    bold &= ~glint & (broad-local < .105*span)
    bold |= rim(7)
    poster = np.select([t < .22, t < .49, t < .76], [0, 85, 170], default=255)
    def frame(values):
        img = Image.fromarray(np.where(subject, values, 255).astype("uint8"))
        return ImageOps.expand(img.crop((x,y,endx,endy)), max(4, round(w*.05)), fill=255)
    return {"Fine Line": frame(np.where(fine,0,255)),
            "Icon": frame(np.where(bold,0,255)),
            "Posterized": frame(np.where(glint,255,np.where(fine,0,poster)))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo", nargs="?", type=Path)
    parser.add_argument("--lines", type=Path, help="Black-on-white lines from the same photo")
    args = parser.parse_args()
    photo = args.photo or OUT / "banjo_isolated_quality.png"
    lines = args.lines
    if args.photo is None and lines is None:
        lines = next((OUT / f"contour_{n}.png" for n in (768,512,384)
                      if (OUT / f"contour_{n}.png").is_file()), None)
    if not photo.is_file() or (lines and not lines.is_file()):
        parser.error(f"Missing file: {photo if not photo.is_file() else lines}")
    print("Line source:", lines or "local contrast fallback")
    results = render(Image.open(photo), Image.open(lines) if lines else None)
    OUT.mkdir(exist_ok=True)
    folder = Path(mkdtemp(prefix="styles-", dir=OUT))
    sheet = Image.new("RGB", (1536, 556), "#211b2d")
    draw = ImageDraw.Draw(sheet)
    for index, (name, image) in enumerate(results.items()):
        image.save(folder / (name.lower().replace(" ", "_") + ".png"))
        x = index * 512
        draw.text((x + 12, 10), name, fill="white", font_size=22)
        sheet.paste(ImageOps.pad(image, (500, 500), color=255), (x + 6, 46))
    path = folder / "preview.png"
    sheet.save(path)
    print(path)
    import os
    if os.name == "nt":
        os.startfile(str(path))


if __name__ == "__main__":
    main()
