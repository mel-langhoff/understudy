"""CPU-only source framing. No changes to the model, prompt or ink finish."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import math
import tempfile
from PIL import Image, ImageOps

MODES = (
    ("Smart auto crop", "smart"),
    ("Close portrait", "close"),
    ("Head & shoulders", "head"),
    ("Full subject", "full"),
    ("Trim white margins (pre-cut photo)", "trim"),
    ("Original composition", "original"),
    ("Manual crop", "manual"),
    ("Classic crop (23.1)", "legacy"),
)
SCENES = ("Photo only", "Landscape", "Architecture")
OBJECTS = ("Animals", "Botanicals", "Insects")


def default_mode(group):
    return "original" if group in SCENES else "smart" if group else "legacy"


def validate(settings):
    mode = settings.crop_mode
    if mode not in {k for _, k in MODES}:
        raise ValueError("Unknown framing mode.")
    if mode in ("close", "head") and not settings.portrait:
        raise ValueError("Close portrait and Head & shoulders require Portraits.")
    if mode == "manual":
        if not valid_box(settings.crop_box):
            raise ValueError("Draw and confirm a manual crop in Preview crop first.")
    elif settings.crop_box is not None:
        raise ValueError("Manual crop coordinates must not be used by automatic modes.")
    if mode != "legacy" and settings.auto_frame:
        raise ValueError("Choose one framing system, not both.")


def valid_box(box, size=None):
    return (isinstance(box, (list, tuple)) and len(box) == 4
            and all(type(v) is int for v in box)
            and 0 <= box[0] < box[2] and 0 <= box[1] < box[3]
            and (size is None or box[2] <= size[0] and box[3] <= size[1]))


def union(boxes):
    return (min(q[0] for q in boxes), min(q[1] for q in boxes),
            max(q[2] for q in boxes), max(q[3] for q in boxes))


def digest(photo):
    im = photo.convert("RGB")
    return hashlib.sha256(str(im.size).encode() + im.tobytes()).hexdigest()


@dataclass
class Analysis:
    key: tuple
    photo: Image.Image
    matte: Image.Image | None
    boxes: list
    face_boxes: list
    foreground: dict
    warning: str
    map_bytes: bytes | None

    def restore(self, folder):
        if self.matte is not None:
            self.matte.save(folder / "foreground-mask.png")
            self.photo.save(folder / "foreground.png")
        if self.map_bytes is not None:
            path = folder / "portrait-map" / "face_map.json"
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(self.map_bytes)


def analysis_key(source, settings):
    return (digest(source), bool(settings.portrait), bool(settings.remove_background),getattr(settings,"manual_mask_sha",""), bool(getattr(settings,"portrait29",False)))


def analyze(root, source, source_path, folder, settings, emit, cancel, isolate_fn=None,
            detect_fn=None,manual_mask=None):
    """Reuse one face map and one segmentation. No model download or ComfyUI."""
    from .foreground import isolate
    from .portrait import detect
    boxes, tight, warning, map_bytes = [], [], "", None
    if cancel():
        raise InterruptedError("Crop cancelled.")
    if settings.portrait:
        emit("Locating portrait faces on CPU…")
        try:
            if getattr(settings,"portrait29",False) and detect_fn is None:
                emit("Portrait 29 · searching original photo, rotated views and small-face crops…")
                found=detect(root,folder,cancel,portrait29=True)
            else:
                found=(detect_fn or detect)(root,folder,cancel)
            boxes=[tuple(b) for b in found if valid_box(b,source.size)]
            map_bytes = (folder / "portrait-map" / "face_map.json").read_bytes()
            data = json.loads(map_bytes)
            if data.get("image_size_wh") != list(source.size):
                raise ValueError("Face map does not match source dimensions.")
            from .quality12 import OVAL
            for face in data["faces"]:
                points = [(float(face["landmarks"][i]["pixel_x"]),
                           float(face["landmarks"][i]["pixel_y"])) for i in OVAL]
                if not all(math.isfinite(v) for p in points for v in p):
                    continue
                b = (max(0, math.floor(min(p[0] for p in points))),
                     max(0, math.floor(min(p[1] for p in points))),
                     min(source.width, math.ceil(max(p[0] for p in points))),
                     min(source.height, math.ceil(max(p[1] for p in points))))
                if valid_box(b, source.size):
                    tight.append(b)
            if len(tight) != len(boxes):
                tight = boxes.copy()
        except InterruptedError:
            raise
        except Exception as e:
            warning = str(e)
            tight = boxes.copy()
            # An invalid or absent map cannot be reused by landmark processing.
            map_bytes = None
            (folder / "portrait-map" / "face_map.json").unlink(missing_ok=True)
    if cancel():
        raise InterruptedError("Crop cancelled.")
    if getattr(settings,"manual_mask_sha",""):
        from .mask25 import composite
        if manual_mask is None:raise ValueError("Edited mask unavailable. Reopen the background editor.")
        emit("Finding artist-edited foreground…")
        photo,matte,foreground=composite(source,manual_mask,settings.manual_mask_sha)
    elif settings.remove_background:
        emit("Finding complete foreground on CPU…")
        photo, matte, foreground = (isolate_fn or isolate)(source_path, source, root)
        if photo.size != source.size or matte.size != source.size:
            raise ValueError("Foreground dimensions do not match the source.")
    else:
        photo, matte, foreground = source.copy(), None, {"status": "disabled"}
    if cancel():
        raise InterruptedError("Crop cancelled.")
    return Analysis(analysis_key(source, settings), photo, matte, boxes, tight,
                    foreground, warning, map_bytes)


def preview_analysis(root, source, settings, emit, cancel, manual_mask=None):
    # The dialog never writes to a run or changes the working Studio image.
    source = source.convert("RGB")
    with tempfile.TemporaryDirectory(prefix="icon-crop-") as tmp:
        folder = Path(tmp)
        source_path = folder / "source.png"
        source.save(source_path)
        return analyze(root, source, source_path, folder, settings, emit, cancel,manual_mask=manual_mask)


def contains(outer, inner):
    return (outer[0] <= inner[0] and outer[1] <= inner[1]
            and outer[2] >= inner[2] and outer[3] >= inner[3])


def clipped(box, size):
    w, h = size
    return (max(0, math.floor(box[0])), max(0, math.floor(box[1])),
            min(w, math.ceil(box[2])), min(h, math.ceil(box[3])))


def mask_bounds(matte):
    if matte is None:
        return None
    # Low cutoff preserves thin antennae/hair and distinct foreground islands.
    return matte.convert("L").point(lambda v: 255 if v >= 16 else 0).getbbox()


def plan(size, mode, group, face_boxes, matte=None, manual=None, subject_hint=None):
    """Plan a deterministic crop in original pixel coordinates.

    Face boxes are estimates, never an instruction to warp or identify a face.
    Automated close modes retain every detected face with room for hair.
    A full-subject fallback avoids guessing foreground from white clothing.
    """
    w, h = size
    original = (0, 0, w, h)
    faces = [tuple(b) for b in face_boxes if valid_box(b, size)]
    subject = mask_bounds(matte) or (subject_hint if mode=="trim" and valid_box(subject_hint,size) else None)
    if mode=="trim":mode="full"
    if subject and not all(contains(subject, b) for b in faces):
        subject = union([subject, *faces])
    result = original
    pad = 0
    reason = "Preserve source composition."
    resolved = mode
    if mode == "manual":
        if not valid_box(manual, size):
            raise ValueError("Manual crop must be inside the original photo.")
        result = tuple(manual)
        reason = "Artist-selected crop."
    elif mode == "original" or (mode == "smart" and group in SCENES):
        resolved = "original"
    elif mode == "full" or not faces:
        if subject:
            result = subject
            pad = max(2, round(max(result[2]-result[0], result[3]-result[1])*.04))
            resolved = "full"
            reason = "Keep every foreground island." if faces or mode == "full" else "No faces detected; retain all foreground."
        else:
            resolved = "original"
            reason = "No reliable foreground mask; keep the original."
    else:
        left, top, right, bottom = union(faces)
        unit = max(max(b[2]-b[0], b[3]-b[1]) for b in faces)
        # Smart is deliberately cautious with small/dispersed group faces,
        # and with an already tightly framed foreground.
        if mode == "smart":
            relevant = subject or original
            sh = relevant[3]-relevant[1]
            sw = relevant[2]-relevant[0]
            group_spread = bottom-top
            if (unit / max(1, sh) < .16 or group_spread > 2.0*unit or len(faces) >= 4
                    or sw > (right-left)+2.8*unit):
                mode = "full"
            elif (right-left) > .64*sw and sh < 2.8*unit:
                mode = "full"
            else:
                mode = "close"
        if mode == "full":
            result = subject or original
            resolved = "full" if subject else "original"
            reason = "Wide, small or already close group; protect the whole subject."
            if subject:
                pad = max(2, round(max(result[2]-result[0], result[3]-result[1])*.03))
        else:
            # Larger bottom margin for shoulders, smaller for close portraits.
            # Anchor upper margin to each face's estimated hair extent.
            bmargin = 1.05 if mode == "head" else .58
            side = .70 if mode == "head" else .50
            result = clipped((left-side*unit, top-.65*unit,
                              right+side*unit, bottom+bmargin*unit), size)
            # If the foreground starts slightly above estimated hair, include it.
            if subject and 0 <= top-subject[1] <= 1.10*unit:
                result = (result[0], min(result[1], subject[1]), result[2], result[3])
            if subject and contains(result, subject):
                result = subject
            if not all(contains(result,b) for b in faces):
                result = original
            if matte is not None and result != original:
                pad = max(2, round(max(result[2]-result[0], result[3]-result[1])*.02))
            resolved = mode
            reason = f"Frame {len(faces)} detected face(s) with hair and shoulder allowance."
    if not valid_box(result, size):
        raise ValueError("Calculated crop is invalid.")
    return {"status": "applied" if result != original or pad else "skipped",
            "source_size": list(size), "crop_box": list(result), "padding": pad,
            "framed_size": [result[2]-result[0]+2*pad, result[3]-result[1]+2*pad],
            "detected_faces": len(faces), "mode": resolved, "reason": reason,
            "faces_outside_crop": sum(not contains(result,b) for b in faces)}


def compose(analysis, settings):
    if settings.crop_mode == "legacy":
        from .portrait import frame
        from .engine import frame_subject
        if settings.auto_frame and settings.portrait:
            out, meta = frame(analysis.photo, analysis.matte, analysis.boxes)
        elif settings.auto_frame and analysis.matte is not None:
            out, meta = frame_subject(analysis.photo, analysis.matte)
        else:
            out, meta = analysis.photo.copy(), {"status": "disabled"}
        meta["requested_mode"] = "legacy"
        return out, meta
    hint=None
    if settings.crop_mode=="trim" and analysis.matte is None:
        from .crop26 import white_bounds
        hint=white_bounds(analysis.photo)
    mode="full" if getattr(settings,"portrait29",False) and settings.crop_mode=="smart" else settings.crop_mode
    meta = plan(analysis.photo.size, mode, settings.subject18,
                analysis.face_boxes, analysis.matte, settings.crop_box, hint)
    if settings.crop_mode=="trim":
        if hint:
            meta["white_margin_bounds"]=list(hint)
            meta["reason"]="Trim existing white margins; preserve all visible material."
        elif analysis.matte is None:
            meta["reason"]="No reliable white margins; keeping original composition."
    meta["requested_mode"] = settings.crop_mode
    box = tuple(meta["crop_box"])
    model_scale=settings.edge/max(meta["framed_size"])
    face_sizes=[round(min(b[2]-b[0],b[3]-b[1])*model_scale)
                for b in analysis.face_boxes if contains(box,b)]
    meta["estimated_face_short_edges"]=face_sizes
    meta["small_face_count"]=sum(v<95 for v in face_sizes)
    out = analysis.photo.crop(box)
    if meta["padding"]:
        out = ImageOps.expand(out, border=meta["padding"], fill="white")
    return out, meta


def visible_guidance(analysis, frame, folder):
    """A manual crop may intentionally exclude faces. Do not prompt for them."""
    if frame.get("requested_mode") != "manual" or not analysis.face_boxes:
        return analysis.boxes
    box = tuple(frame["crop_box"])
    visible = [i for i,b in enumerate(analysis.face_boxes) if contains(box,b)]
    if len(visible) == len(analysis.face_boxes):
        return analysis.boxes
    path = folder / "portrait-map" / "face_map.json"
    if path.is_file():
        original = path.read_bytes()
        path.with_name("original-face-map.json").write_bytes(original)
        data = json.loads(original)
        if len(data.get("faces",[])) == len(analysis.face_boxes):
            data["faces"] = [data["faces"][i] for i in visible]
            if "face_count" in data:
                data["face_count"] = len(visible)
            path.write_text(json.dumps(data),encoding="utf8")
        else:
            path.unlink()
    return [analysis.boxes[i] for i in visible if i < len(analysis.boxes)]
