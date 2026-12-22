"""Reference isolation and conservative, local similarity diagnostics.

No face recognition, semantic segmentation, network calls, or learned identity score.
"""

from PIL import Image, ImageOps, ImageFilter, ImageChops, ImageStat

SIZE = (96, 96)
ROLES = {"none", "text_style", "full_style", "draft", "refinement"}


def rgb(im):
    rgba = im.convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert(
        "RGB"
    )


def normalized(im):
    return ImageOps.autocontrast(
        rgb(im).convert("L").resize(SIZE, Image.Resampling.LANCZOS), cutoff=1
    )


def edges(im):
    return normalized(im).filter(ImageFilter.FIND_EDGES).crop((2, 2, 94, 94))


def diff(a, b):
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0] / 255


def similarity(a, b):
    """Low-resolution tone/edge distance; 0 means identical, not identical identity."""
    return {
        "tone": round(diff(normalized(a), normalized(b)), 4),
        "edges": round(diff(edges(a), edges(b)), 4),
    }


def describe_style(im, mode):
    """Only statistics leave the guide: no subject pixels or spatial arrangement."""
    im = rgb(im)
    im.thumbnail((192, 192), Image.Resampling.LANCZOS)
    gray = im.convert("L")
    hist = gray.histogram()
    n = sum(hist)
    dark, light = sum(hist[:64]) / n, sum(hist[192:]) / n
    density = sum(edges(im).histogram()[64:]) / (92 * 92)
    text = (
        f"Use the selected medium with {'strong dense dark masses' if dark > .30 else 'restrained dark masses'}, "
        f"{'ample open highlights' if light > .35 else 'controlled highlight areas'}, and "
        f"{'fine frequent marks' if density > .25 else 'more spacious intentional marks'}."
    )
    if mode == "Artistic":
        palette = im.quantize(colors=5)
        colors = palette.getpalette()
        indexes = sorted(palette.getcolors(), reverse=True)
        swatches = [
            "#%02x%02x%02x" % tuple(colors[i * 3 : i * 3 + 3])
            for n, i in indexes
            if n > 0
        ]
        text += " Optional palette accents: " + ", ".join(swatches) + "."
        text += " Preserve distinguishing subject colors where needed."
    return text


def diagnose(source, art, guide=None, role="none", raw=None):
    src = similarity(source, art)
    report = {
        "source_distance": src,
        "guide_distance": None,
        "flags": [],
        "blocked": False,
    }
    gray = art.convert("L")
    if gray.getextrema()[1] - gray.getextrema()[0] < 15:
        report["flags"].append("Almost blank: no usable contrast.")
        report["blocked"] = True
    if src["tone"] < 0.035 and src["edges"] < 0.025:
        report["flags"].append(
            "Looks very close to source tones and edges. Check whether the style was actually redrawn."
        )
    if guide is not None and role == "full_style":
        # Compare both finished and raw artwork. Near-exact whole-guide matches
        # are strong evidence, but cropped/transformed copies may go undetected.
        pairs = [(similarity(guide, art), src)]
        if raw is not None:
            pairs.append((similarity(guide, raw), similarity(source, raw)))
        best, corresponding = min(pairs, key=lambda x: x[0]["tone"] + x[0]["edges"])
        report["guide_distance"] = best
        if (
            best["tone"] < 0.04
            and best["edges"] < 0.03
            and corresponding["tone"] > best["tone"] + 0.06
        ):
            report["flags"].append(
                "Near-duplicate of the external reference. Rework this take before training."
            )
            report["blocked"] = True
        elif (
            best["tone"] < 0.12
            and best["edges"] < 0.09
            and corresponding["tone"] > best["tone"] + 0.04
        ):
            report["flags"].append(
                "Closer to the guide than the source in coarse image structure. Inspect for copied props or subjects."
            )
    return report


def archived_report(path, data, source, art, raw):
    from .takes import read

    role = data.get("guide_role")
    # Older releases used full/corner image references by default.
    if role is None:
        role = (
            "refinement"
            if data.get("correction") or data.get("guide_name") == "Prior take"
            else "full_style"
        )
    guide = (
        read(path / "guide.png")
        if role == "full_style" and (path / "guide.png").is_file()
        else None
    )
    # Explicit manual retouches should be assessed as the finished image,
    # not automatically condemned because they repaired an earlier raw output.
    if data.get("operation") == "Manual correction":
        raw = None
    return diagnose(source, art, guide, role, raw)
