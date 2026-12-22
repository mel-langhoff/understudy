from pathlib import Path
from PIL import Image
from .render import label

HERE = Path(__file__).parent
STUDIES = (HERE / "studies.txt").read_text("utf8").splitlines()
PLATES = (HERE / "plates.txt").read_text("utf8").splitlines()
if len(STUDIES) != 57 or len(PLATES) != 57:
    raise RuntimeError("Incomplete costume collection")
FREEDOM = {
    "Faithful": "Preserve the source geometry and layout. Render all visible surfaces in the selected medium.",
    "Illustrative": "Reconstruct all visible surfaces as deliberate illustrated marks and shapes. Use the same medium across the entire subject; do not paste a photograph into a decorative frame.",
    "Experimental": "Push abstraction and rhythm within the visible shapes. Keep the subject recognizable and preserve the overall silhouette.",
}
IDENTITY = {
    "Strict": "Preserve distinctive visible features, their proportions, relative positions and original value relationships. For faces, retain the exact expression, gaze, outline and relationship between the jaw and neck. For nonhuman subjects preserve their characteristic shapes. Never add anatomy or accessories that are absent.",
    "Natural": "Keep distinguishing features, age, expression, gaze and proportions. Simplify secondary detail.",
    "Loose": "Allow stylized proportions while retaining defining features and expression.",
}
MATCH = [
    4,
    7,
    4,
    10,
    27,
    36,
    19,
    10,
    11,
    15,
    42,
    7,
    2,
    14,
    55,
    43,
    38,
    3,
    49,
    2,
    23,
    41,
    14,
    50,
    29,
    36,
    36,
    23,
    50,
    40,
    43,
    49,
    44,
    56,
    30,
    51,
    44,
    44,
    44,
    32,
    56,
    56,
    24,
    30,
    34,
    8,
    56,
    30,
    40,
    8,
    1,
    26,
    17,
    16,
    46,
    48,
    45,
]


def atlas_id(base):
    return base if base > 0 else MATCH[-base - 1]


def atlas_image(base):
    i = atlas_id(base)
    if i == 1:
        box = (28, 126, 269, 368)
    else:
        if i < 10:
            r, c = divmod(i - 2, 4)
            c += 2
        else:
            r, c = divmod(i - 10, 6)
            r += 2
        x = 28 + c * 125
        y = [126, 269, 411, 553, 696, 838, 981, 1123, 1265, 1407][r]
        box = (x, y, x + 114, y + 116)
    with Image.open(HERE / "banjo.webp") as sheet:
        return (
            sheet.convert("RGB").crop(box).resize((384, 384), Image.Resampling.LANCZOS)
        )


def compose(
    base,
    mode,
    notes="",
    reference=False,
    freedom="Illustrative",
    identity="Strict",
    custom=False,
    correction="",
    guide_description="",
    draft=False,
):
    if not 1 <= abs(base) <= 57 or mode not in ("Artistic", "Stencil"):
        raise ValueError("Unknown costume or mode")
    medium = label(base).split("  ", 1)[1]
    brief, _, palette = (
        STUDIES[base - 1] if base > 0 else PLATES[-base - 1]
    ).partition("|")
    parts = [
        "Redraw the subject visible in image 1. Image 1 is the sole authority for identity, subject count, pose, proportions, occlusions, objects and composition. Preserve every distinguishing visible feature. Never invent absent parts or props."
    ]
    if correction:
        parts += [
            "Edit the artwork in image 2. Use image 1 to restore likeness. Preserve unaffected design elements.",
            "Required correction: " + correction,
        ]
    elif draft:
        parts += [
            "Image 2 is a preliminary illustration of image 1. Use it only for the existing scene structure and drawing landmarks; when it disagrees, follow image 1. Re-render the actual subject in the requested medium."
        ]
    elif reference:
        parts += [
            "Image 2 is a separate style example, not a subject. Borrow its mark shapes and edge treatment only. Exclude all of its subjects, props, patterns and composition unless visible in image 1."
        ]
    parts += [IDENTITY[identity], FREEDOM[freedom]]
    if mode == "Stencil":
        parts += [
            "Draw a hand-engraving stencil. Black cuts on white paper, open highlights, separated readable contours and generous white gaps. Simplify dense textures for a 4 by 6 inch print. Avoid gray wash, gradients and photographic shading."
        ]
    if not custom:
        parts += [f"Rebuild the subject itself in the {medium} technique.", brief]
        if mode == "Artistic" and palette:
            parts.append(palette)
    if guide_description:
        parts.append(guide_description)
    parts.append(
        "Technique descriptions are instructions for marks, not an inventory of things to draw; only apply anatomical or object examples to parts actually present in image 1."
    )
    if notes.strip():
        parts.append("Artist direction: " + notes.strip())
    if mode == "Stencil":
        parts.append(
            "Translate decorative and tonal effects into clean black marks on white. Keep important visible landmarks distinct, with well-separated intersecting shapes."
        )
    parts.append(
        "One finished artwork. No added objects, lettering, panels or watermarks."
    )
    return " ".join(parts)


def structural_draft(subject_direction=""):
    return " ".join(
        [
            "Create a faithful hand-drawn study of image 1. This is a preliminary illustration, not a different scene.",
            "Match the subject count, composition, pose, silhouettes, facial expressions if present, and all original objects. Preserve relative sizes, overlaps and visible anatomy. Retain the original value relationships with clear, intentional edges and modest simplified shading.",
            "Remove distracting surface noise. Do not invent background decorations, accessories or new details. Do not crop the subject or change the framing.",
            subject_direction,
        ]
    )


def prepare_source(source, fit):
    rgba = source.convert("RGBA")
    if fit and rgba.getchannel("A").getextrema() != (255, 255):
        rect = rgba.getchannel("A").point(lambda a: 255 if a >= 70 else 0).getbbox()
        if not rect:
            raise ValueError("The subject mask is empty.")
        x, y, r, b = rect
        pad = max(4, round(0.14 * max(r - x, b - y)))
        rgba = rgba.crop((x - pad, y - pad, r + pad, b + pad))
    bg = Image.new("RGB", rgba.size, "white")
    bg.paste(rgba, mask=rgba.getchannel("A"))
    return bg
