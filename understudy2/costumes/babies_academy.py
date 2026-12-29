"""Offline style curriculum lookup; never returns reference image pixels."""
from functools import lru_cache
from pathlib import Path
import json

@lru_cache(maxsize=1)
def curriculum():
    data=json.loads(Path(__file__).with_name("babies_curriculum.json").read_text("utf8"))
    if data.get("version")!=1 or data.get("count")!=684 or set(data["styles"])!={str(i) for i in range(1,58)}:
        raise ValueError("57 Babies curriculum incomplete; reinstall Academy.")
    return data

def lesson(base, medium, mode, legacy):
    # Negative IDs are separately named engraving plates, NOT the 57 positive styles.
    if base<=0:return legacy
    row=curriculum()["styles"][str(base)]
    if row["name"]!=medium:raise ValueError("Academy style ID/name mismatch: "+medium)
    r=row["recipe"]
    fields=[
        r["subject_neutral_artistic_description"],
        "Mark-making: "+"; ".join(r["recommended_mark_making"]),
        "Line weight: "+r["line_weight_characteristics"],
        "Shadows: "+r["shadow_rendering_characteristics"],
        "Negative space: "+r["negative_space_characteristics"],
        "Texture: "+r["texture_characteristics"],
        "Ornament: "+r["decorative_characteristics"],
        "Avoid: "+"; ".join(r["techniques_to_avoid"]),
    ]
    if mode=="Artistic":
        fields.append("The examples teach mark-making and contrast; interpret ink and white as the selected palette's dark and light values when color is requested.")
    else:
        fields.append("Retain the style's characteristic marks using only black and white; individual features and readable lettering take priority over shadow coverage. Avoid filling an entire face with black or inventing contours.")
    fields.append("Use only the source photograph for geometry, identity and composition; do not introduce exemplar subjects or decorative objects. Preserve the artist's explicit direction.")
    return ". ".join(x.rstrip(".") for x in fields)+"."

def evidence(base, medium, custom=False, revision=False):
    if custom or revision or base<=0:return None
    row=curriculum()["styles"][str(base)]
    if row["name"]!=medium:raise ValueError("Academy style ID/name mismatch")
    return {"version":1,"style_id":base,"name":medium,"reference_examples_verified":12,"method":"text recipe; no visual reference conditioning"}
