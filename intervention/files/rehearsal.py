"""Local review, grouped splits and an experimental pixel classifier."""

from datetime import datetime, timezone
import hashlib, json, zipfile, tempfile, os
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter, ImageChops, ImageStat
from .takes import read, finish
from .wardrobe import write
from .guard import archived_report


def digest(im):
    return hashlib.sha256(
        str(im.size).encode() + im.convert("RGB").tobytes()
    ).hexdigest()


def load(p, default=None):
    return json.loads(p.read_text("utf8")) if p.is_file() else default


def analyze(src, out, mode):
    gray = out.convert("L")
    hist = gray.histogram()
    n = sum(hist)
    ink = sum(hist[:128]) / n
    mid = sum(hist[1:255]) / n
    edge = gray.filter(ImageFilter.FIND_EDGES)
    if min(gray.size) > 4:
        edge = edge.crop((1, 1, gray.width - 1, gray.height - 1))
    density = sum(edge.histogram()[80:]) / (edge.width * edge.height)
    a = ImageOps.autocontrast(src.convert("L").resize((64, 64)))
    b = ImageOps.autocontrast(gray.resize((64, 64)))
    delta = ImageStat.Stat(ImageChops.difference(a, b)).mean[0] / 255
    issues = []
    if gray.getextrema()[1] - gray.getextrema()[0] < 15:
        issues.append("Almost blank. Restore subject contrast.")
    if mode == "Stencil":
        if ink > 0.64:
            issues.append(
                "Open white gaps around heavy shadows and separate adjacent contours."
            )
        if ink < 0.025:
            issues.append("Strengthen the main silhouette and reconnect weak outlines.")
        if mid > 0.001:
            issues.append("Use solid black cuts on white.")
        if density > 0.30:
            issues.append(
                "Reduce dense texture and keep the edges of important features."
            )
    if delta < 0.045:
        issues.append("Redraw the subject itself using the selected medium.")
    return dict(
        ink=ink, intermediate=mid, edge=density, tone_change=delta, issues=issues
    )


def review(path, decision, category, reason, note, benchmark):
    if decision not in ("Unreviewed", "Approved", "Rework", "Rejected"):
        raise ValueError("Unknown decision")
    if decision in ("Rejected", "Rework") and not (reason or note.strip()):
        raise ValueError("Choose a reason or enter a correction.")
    if decision == "Approved" and len(read(path / "art.png").getcolors(1) or []) == 1:
        raise ValueError("A flat, single-color take cannot be approved.")
    if decision == "Approved":
        meta = load(path / "take.json", {})
        if meta.get("stage") == "draft":
            raise ValueError(
                "This is a preliminary structure study. Review the final styled take instead."
            )
        guard = archived_report(
            path,
            meta,
            read(path / "source.png"),
            read(path / "art.png"),
            read(path / "raw.png"),
        )
        if guard["blocked"]:
            raise ValueError(
                "This take is blocked from training: " + " ".join(guard["flags"])
            )
    write(path.parent / "split.json", dict(benchmark=bool(benchmark)))
    write(
        path / "review.json",
        dict(
            decision=decision,
            category=category,
            reason=reason,
            note=note.strip(),
            time=datetime.now(timezone.utc).isoformat(),
        ),
    )


def collect(home):
    rows = []
    stats = dict(duplicates=0, skipped=0, rejected=0, rework=0)
    for f in sorted((home / "costume-history").glob("*/*/review.json")):
        p = f.parent
        if p.name.startswith("."):
            continue
        try:
            r = load(f)
            if r["decision"] != "Approved":
                key = r["decision"].lower()
                if key in ("rejected", "rework"):
                    stats[key] += 1
                continue
            d = load(p / "take.json")
            src, art, raw = [read(p / n) for n in ("source.png", "art.png", "raw.png")]
            if raw.size != art.size or art.getcolors(1) or d.get("stage") == "draft":
                raise ValueError("Invalid target or preliminary draft.")
            if archived_report(p, d, src, art, raw)["blocked"]:
                raise ValueError("Blocked by reference/contrast check.")
            rows.append(
                dict(
                    path=p,
                    group=p.parent.name,
                    source=digest(src),
                    target=digest(art),
                    raw=digest(raw),
                    review=r,
                    mode=d["mode"],
                    style=d["style"],
                    take=d["id"],
                    benchmark=load(p.parent / "split.json", {}).get("benchmark", False),
                )
            )
        except (ValueError, KeyError, TypeError, OSError, AttributeError):
            stats["skipped"] += 1
    # Hold out all connected originals, inputs, raw outputs and targets together.
    blocked = set()

    def keys(x):
        return {x[k] for k in ("group", "source", "raw", "target")}

    for x in rows:
        if x["benchmark"]:
            blocked.update(keys(x))
    while True:
        before = len(blocked)
        for x in rows:
            if blocked & keys(x):
                blocked.update(keys(x))
        if before == len(blocked):
            break
    seen = set()
    kept = []
    for x in rows:
        x["split"] = "benchmark" if blocked & keys(x) else "train"
        if x["target"] in seen:
            stats["duplicates"] += 1
            continue
        seen.add(x["target"])
        kept.append(x)
    return kept, stats


def export(home, dest):
    rows, stats = collect(home)
    if not rows:
        raise ValueError("Approve a take before exporting.")
    dest = Path(dest)
    with tempfile.NamedTemporaryFile(delete=False, dir=dest.parent) as f:
        tmp = Path(f.name)
    try:
        with zipfile.ZipFile(tmp, "w") as z:
            lines = []
            for i, x in enumerate(rows):
                folder = x["split"] + f"/{i:05d}/"
                record = {k: v for k, v in x.items() if k != "path"}
                for k, name in [
                    ("source", "source.png"),
                    ("target", "art.png"),
                    ("raw", "raw.png"),
                ]:
                    record[k + "_file"] = folder + name
                    z.write(x["path"] / name, folder + name)
                meta = load(x["path"] / "take.json")
                record["settings"] = {
                    k: meta.get(k)
                    for k in (
                        "prompt",
                        "identity",
                        "freedom",
                        "seed",
                        "operation",
                        "correction",
                        "threshold",
                        "guide_name",
                        "adapter",
                        "strength",
                        "subject",
                        "reference_mode",
                        "guide_role",
                        "guide_description",
                        "pipeline",
                        "stage",
                        "draft_id",
                        "workflow",
                    )
                }
                if (x["path"] / "guide.png").is_file():
                    record["guide_file"] = folder + "guide.png"
                    z.write(x["path"] / "guide.png", record["guide_file"])
                lines.append(json.dumps(record, ensure_ascii=False))
            z.writestr("manifest.jsonl", "\n".join(lines) + "\n")
            z.writestr("summary.json", json.dumps(stats))
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
    return len(rows)


def features(raw):
    tone = ImageOps.autocontrast(raw.convert("L"), cutoff=0.25)
    nearby = tone.filter(ImageFilter.GaussianBlur(max(1, min(raw.size) / 90)))
    contrast = ImageChops.subtract(tone, nearby, 1, 128)
    return ImageChops.add(
        tone.point(lambda v: v // 8 * 8),
        contrast.point(lambda v: min(7, max(0, (v - 96) // 8))),
    )


def predict(raw, model):
    return features(raw).point(model["lookup"]).convert("RGB")


def overlap(a, b):
    a, b = [im.convert("L").point(lambda v: 255 if v < 128 else 0) for im in (a, b)]
    return ImageChops.darker(a, b).histogram()[255] / max(
        1, ImageChops.lighter(a, b).histogram()[255]
    )


def train(home):
    rows, stats = collect(home)
    valid = [
        x
        for x in rows
        if x["mode"] == "Stencil"
        and load(x["path"] / "take.json").get("operation") != "Learned ink"
    ]
    training = [x for x in valid if x["split"] == "train"]
    held = [x for x in valid if x["split"] == "benchmark"]
    if len({x["group"] for x in training}) < 2 or not held:
        raise ValueError(
            "Approve stencils from at least three different photos. Reserve one photo for benchmarking and leave two for training. Learned predictions are excluded."
        )
    counts = [0] * 256
    dark = [0] * 256
    for x in training:
        p = x["path"]
        feat = features(read(p / "raw.png"))
        mask = read(p / "art.png").convert("L").point(lambda v: 255 if v < 128 else 0)
        total = feat.histogram()
        ink = feat.histogram(mask)
        pixels = sum(total)
        for i in range(256):
            counts[i] += total[i] / pixels
            dark[i] += ink[i] / pixels
    # A small prior falls back to the standard cutoff in unseen bins.
    lookup = [
        0 if 2 * dark[i] + (0.0005 if i < 128 else -0.0005) > counts[i] else 255
        for i in range(256)
    ]
    model = dict(
        version=1,
        lookup=lookup,
        examples=len(training),
        benchmark=len(held),
        created=datetime.now(timezone.utc).isoformat(),
        training_targets=[x["target"] for x in training],
    )
    score = []
    for x in held:
        raw = read(x["path"] / "raw.png")
        goal = read(x["path"] / "art.png")
        score.append([overlap(finish(raw), goal), overlap(predict(raw, model), goal)])
    model["baseline"], model["learned"] = [sum(s) / len(s) for s in zip(*score)]
    write(home / "ink-candidate.json", model)
    return model
