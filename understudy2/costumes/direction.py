from pathlib import Path
from PIL import Image
from .render import label

HERE = Path(__file__).parent
STUDIES = (HERE / "studies.txt").read_text("utf8").splitlines()
PLATES = (HERE / "plates.txt").read_text("utf8").splitlines()
if len(STUDIES) != 57 or len(PLATES) != 57:
    raise RuntimeError("Incomplete costume collection")
FREEDOM = {
    "Faithful": "Trace the source geometry precisely. Change only the medium and surface marks.",
    "Illustrative": "Redesign all surfaces as deliberate illustrated shapes, including faces, hands and fabric. Use the same medium across the entire image.",
    "Experimental": "Push abstraction, rhythm and unusual composition in the shapes, clothing and surroundings. Keep the subject recognizable.",
}
IDENTITY = {
    "Strict": "Match eye spacing, skin value relationships, hairline, facial hair, cheek volume, full chin, headwear angle and jaw-to-neck separation. Keep each person's own features.",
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
):
    if not 1 <= abs(base) <= 57 or mode not in ("Artistic", "Stencil"):
        raise ValueError("Unknown costume or mode")
    medium = label(base).split("  ", 1)[1]
    brief, _, palette = (
        STUDIES[base - 1] if base > 0 else PLATES[-base - 1]
    ).partition("|")
    parts = [
        "Use the first reference, <ref_image_0>, as the sole authority for subject identity and composition. Preserve exact subject count, face shape, expression, eye spacing, age, positions, pose, anatomy, existing accessories and what each hand holds. Keep empty hands empty. Do not substitute a generic face."
    ]
    if correction:
        parts += [
            "Edit <ref_image_1>, the first draft, using <ref_image_0> as the sole authority for likeness, pose and anatomy. Preserve unaffected design elements and do not import unrelated subjects.",
            "Required correction: " + correction,
        ]
    elif reference:
        parts += [
            "Use <ref_image_1> only as a visual sample of mark making, palette and edge treatment. Invent an original arrangement appropriate to the first photograph. Never trace or copy its subjects, species, props, floral arrangement, frame or layout."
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
        if mode == "Artistic":
            parts.append("Redraw the face, eyes, hair, hands, clothing and accessories in this medium too. Do not paste an unchanged photograph inside a decorative border. Style the entire subject. Build decorative forms to suit this particular composition, not a stock template.")
    if notes.strip():
        parts.append("Artist direction: " + notes.strip())
    if mode == "Stencil":
        parts.append(
            "Translate all decoration and tonal effects into sparse black marks on white. Protect the eyes and separate the jaw from the collar."
        )
    parts.append(
        "One finished artwork filling the canvas. No added subjects, invented accessories, text, panels, print borders or watermarks. Ornament is allowed only where the selected medium calls for it."
    )
    return " ".join(parts)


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
