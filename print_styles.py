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
    # Scale marks to the portrait so spacing survives resolution changes.
    unit = max(.65, w / 720)
    ygrid, xgrid = np.indices(subject.shape, dtype=np.float32) / unit
    shade = 1 - np.clip(t, 0, 1)
    edges = (ink & ~glint)
    heavy = blur(edges, 1.5*unit) > .39

    def frame(black):
        pixels = np.where(black & subject, 0, 255).astype('uint8')
        crop = Image.fromarray(pixels).crop((x,y,endx,endy))
        return ImageOps.expand(crop, max(4, round(w*.05)), fill=255)

    def band(phase, width):
        return np.abs((phase + .5) % 1 - .5) < .5 * np.clip(width,0,1)

    # Broad hand-cut channels with irregular ridges.
    rng = np.random.default_rng(42)
    grain = rng.random((rgba.height,rgba.width), dtype=np.float32)
    wave = local * 14 + 3*np.sin(ygrid/34 + xgrid/70)
    grain_phase = (xgrid + .38*ygrid + wave + grain*1.3) / 12
    wood = band(grain_phase, 1.55*shade-.29) | heavy | rim(5)

    # Curved intaglio strokes, with a second pass only in shadow.
    curl = 6*np.sin(xgrid/60 + ygrid/95) + 9*local
    etched = band((ygrid + .24*xgrid + curl)/7, .80*shade-.04)
    etched |= band((xgrid - .45*ygrid - curl)/9, .96*shade-.53)

    # Jittered dot centers with density controlled by local darkness.
    spacing = max(3, round(5*unit))
    dots = Image.new("L", rgba.size)
    pen = ImageDraw.Draw(dots)
    yy, xx = np.mgrid[0:rgba.height:spacing,0:rgba.width:spacing]
    for grid,limit in ((yy,rgba.height),(xx,rgba.width)):
        grid += rng.integers(0,spacing,grid.shape)
        np.minimum(grid,limit-1,out=grid)
    values = shade[yy,xx]
    keep = subject[yy,xx] & (rng.random(xx.shape) < values**.72)
    for i,j,d in zip(xx[keep],yy[keep],values[keep]):
        r = max(0,round(spacing*(.13+.4*d)))
        i,j = int(i),int(j)
        if r:
            pen.ellipse((i-r,j-r,i+r,j+r),fill=255)
        else:
            pen.point((i,j),fill=255)

    # Regular angled screen with dots that merge in deep shadow.
    u = (.866*xgrid + .5*ygrid)/11
    v = (.866*ygrid - .5*xgrid)/11
    screen = ((u % 1)-.5)**2 + ((v % 1)-.5)**2 < .38*shade**1.2

    # Solid relief shapes with long tapered gouges.
    mass = tone(8*unit) < low + .55*span
    cuts = band((ygrid-.54*xgrid+curl)/19, .65-shade+.21*np.sin(xgrid/19))
    lino = ((mass & ~cuts) | heavy | rim(7)) & ~glint

    # White scratches cut into a black ground.
    scratches = band((xgrid-.6*ygrid+wave+grain)/5, (.96-shade)*(.7+.25*grain))
    scratch = (~scratches | edges | rim(3)) & ~glint
    return {"Woodcut": frame(wood & ~glint),
            "Engraving": frame((etched | edges | rim(3)) & ~glint),
            "Stippling": frame(((np.asarray(dots)>0) | edges | rim(3)) & ~glint),
            "Halftone": frame((screen | heavy | rim(3)) & ~glint),
            "Linocut": frame(lino),
            "Scratchboard": frame(scratch)}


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
    folder = Path(mkdtemp(prefix="prints-", dir=OUT))
    sheet = Image.new("RGB", (1536, 1112), "#211b2d")
    draw = ImageDraw.Draw(sheet)
    for index, (name, image) in enumerate(results.items()):
        image.save(folder / (name.lower().replace(" ", "_") + ".png"))
        x, top = index % 3 * 512, index // 3 * 556
        draw.text((x + 12, top + 10), name, fill="white", font_size=22)
        sheet.paste(ImageOps.pad(image, (500, 500), color=255), (x + 6, top + 46))
    path = folder / "preview.png"
    sheet.save(path)
    print(path)
    import os
    if os.name == "nt":
        os.startfile(str(path))


if __name__ == "__main__":
    main()
