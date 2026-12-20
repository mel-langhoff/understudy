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
    # Add a silhouette and suppress marks outside the subject.
    inside = np.asarray(mask.filter(ImageFilter.MinFilter(5))) >= 128
    ink = subject & (ink | ~inside)
    tones = np.asarray(gray.filter(ImageFilter.GaussianBlur(2)))
    low, high = np.percentile(tones[subject], [3, 97])
    t = np.clip((tones.astype(float) - low) / max(high - low, 1), 0, 1)
    icon = Image.fromarray(np.where(subject & (t < .33), 0, 255).astype('uint8'))
    icon = icon.filter(ImageFilter.MedianFilter(5))
    poster = np.select([t < .25, t < .50, t < .75], [0, 85, 170], default=255)
    def paint(values):
        return Image.fromarray(np.where(ink, 0, np.where(subject, values, 255)).astype('uint8'))
    return {"Fine Line": paint(255), "Icon": paint(np.asarray(icon)), "Posterized": paint(poster)}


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
