"""Local, versioned take archive, partitioned by the original photograph."""

import hashlib, json, uuid, tempfile, shutil
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageOps


def finish(raw, threshold=128):
    gray = ImageOps.grayscale(raw)
    # Pull in faint paper and ink endpoints before applying a single crisp cutoff.
    gray = ImageOps.autocontrast(gray, cutoff=0.25)
    return gray.point(lambda x: 255 if x >= threshold else 0).convert("RGB")


def read(path):
    with Image.open(path) as im:
        return im.convert("RGB")


class Archive:
    def __init__(self, home, photo):
        digest = hashlib.sha256(
            str(photo.size).encode() + photo.convert("RGBA").tobytes()
        ).hexdigest()
        self.root = Path(home) / "costume-history" / digest

    def list(self):
        result = []
        for file in sorted(self.root.glob("*/take.json")):
            if file.parent.name.startswith("."):
                continue
            try:
                data = json.loads(file.read_text("utf8"))
                if all(
                    (file.parent / n).is_file()
                    for n in ["source.png", "raw.png", "art.png"]
                ) and all(
                    k in data
                    for k in (
                        "style",
                        "mode",
                        "seed",
                        "prompt",
                        "id",
                        "base",
                        "identity",
                        "freedom",
                        "notes",
                        "custom",
                    )
                ):
                    result.append((file.parent, data))
            except (OSError, ValueError, TypeError):
                continue
        return result

    def add(self, source, raw, guide, meta):
        self.root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-" + uuid.uuid4().hex[:6]
        path = self.root / stamp
        tmp = Path(tempfile.mkdtemp(prefix=".pending-", dir=self.root))
        data = dict(
            meta,
            id=stamp,
            version=3,
            created=datetime.now().astimezone().isoformat(timespec="seconds"),
        )
        try:
            source.save(tmp / "source.png")
            raw.save(tmp / "raw.png")
            if guide is not None:
                guide.save(tmp / "guide.png")
            art = finish(raw, data["threshold"]) if data["mode"] == "Stencil" else raw
            art.save(tmp / "art.png")
            (tmp / "take.json").write_text(
                json.dumps(data, indent=2, ensure_ascii=False), "utf8"
            )
            tmp.rename(path)
        finally:
            if tmp.exists():
                shutil.rmtree(tmp)
        return path, data
