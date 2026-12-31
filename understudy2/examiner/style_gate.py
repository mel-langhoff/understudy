"""Conservative Icon raw-art diagnostic. Never judges likeness or approves artwork."""
from pathlib import Path
import numpy as np
from PIL import Image
VERSION="3.0"

def rgb(image):
    rgba=image.convert("RGBA")
    white=Image.new("RGBA",rgba.size,"white")
    white.alpha_composite(rgba)
    return np.asarray(white.convert("RGB"),dtype=np.int16)

def luma(a):
    return np.sum(a*np.array([.299,.587,.114]),axis=2)

def rate(a):
    return round(float(np.mean(a)),5)

def inspect(reference,raw):
    """Same-frame aligned images only. Metrics are evidence, not style scores."""
    if reference.size!=raw.size:
        return {"version":VERSION,"decision":"manual_review","reasons":["reference_raw_size_mismatch"],"artist_approved":False}
    w,h=raw.size
    if min(w,h)<32:
        return {"version":VERSION,"decision":"manual_review","reasons":["image_too_small"],"artist_approved":False}
    a,b=rgb(reference),rgb(raw)
    s,r=luma(a),luma(b)
    # Exclude the white surrounding canvas, but include new ink outside the source.
    src=s<235
    subject=src|(r<235)
    if int(subject.sum())<256 or int(src.sum())<256:
        return {"version":VERSION,"decision":"manual_review","reasons":["insufficient_subject_evidence"],"artist_approved":False}
    chroma=b.max(2)-b.min(2)
    colored=rate(chroma[subject]>15)
    mid=rate((r[subject]>32)&(r[subject]<223))
    full_dark=rate(r<70)
    subject_dark=rate(r[subject]<70)
    error=round(float(np.abs(s-r)[src].mean()/255),5)
    source_correlation=None
    if np.std(s[src])>5 and np.std(r[src])>5:
        source_correlation=round(float(np.corrcoef(s[src],r[src])[0,1]),5)
    flags=[]
    if colored>.04:flags.append("visible_color_in_icon_raw")
    if mid>.65 and error<.12:flags.append("source_like_continuous_tone")
    if not flags and mid>.65:flags.append("continuous_tone_requires_review")
    if subject_dark<.01 or subject_dark>.98:flags.append("extreme_subject_ink_coverage")
    # A strict failure is a review hold, not automatic deletion or image edit.
    decision="hold_for_style_review" if flags else "manual_review_no_style_flags"
    return {"version":VERSION,"decision":decision,"reasons":flags,"artist_approved":False,
            "metrics":{"subject_fraction":rate(subject),"colored_subject_fraction":colored,
            "mid_tone_subject_fraction":mid,"raw_dark_fraction":full_dark,"subject_dark_fraction":subject_dark,
            "source_luma_mae":error,"source_luma_correlation":source_correlation},
            "thresholds":{"chroma_delta":15,"color_fraction":.04,"mid_tone_fraction":.65,"source_luma_mae":.12},
            "note":"Heuristic for same-frame Icon output, not an artistic quality or likeness score. Review all candidates including those without flags. No automatic retry."}

def inspect_folder(folder):
    p=Path(folder)
    with Image.open(p/"reference.png") as ref,Image.open(p/"raw.png") as raw:
        return inspect(ref,raw)
