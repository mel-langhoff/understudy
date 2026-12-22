"""User-owned recipes. The permanent atlas IDs and the user's collections are independent."""

import json, os, tempfile, uuid
from pathlib import Path
from dataclasses import dataclass, asdict, replace
from .render import label


@dataclass(frozen=True)
class Recipe:
    name: str
    base: int
    collection: str = "My Wardrobe"
    mode: str = "Artistic"
    ink: int = 128
    weight: int = 0
    contrast: int = 100
    detail: int = 45
    inverse: bool = False

    def __post_init__(self):
        for s in (self.name, self.collection):
            if (
                not isinstance(s, str)
                or not s.strip()
                or len(s) > 80
                or not s.isprintable()
            ):
                raise ValueError(
                    "Use a name and collection of 1–80 printable characters."
                )
        for x, lo, hi in [
            (self.base, -57, 57),
            (self.ink, 1, 254),
            (self.weight, -3, 3),
            (self.contrast, 25, 220),
            (self.detail, 0, 100),
        ]:
            if type(x) != int or not lo <= x <= hi:
                raise ValueError("Setting outside supported range")
        if (
            self.base == 0
            or self.mode not in ("Artistic", "Stencil")
            or type(self.inverse) != bool
        ):
            raise ValueError("Unknown recipe type")


def builtins():
    return {
        str(i): Recipe(
            label(i).split("  ", 1)[1],
            i,
            "Portrait studies" if i > 0 else "Engraving",
            "Artistic" if i > 0 else "Stencil",
        )
        for sign in (1, -1)
        for i in range(sign, sign * 58, sign)
    }


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fh:
        tmp = Path(fh.name)
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class Wardrobe:
    def __init__(self, path, old_stars=()):
        self.path = Path(path)
        self.defaults = builtins()
        data = json.loads(self.path.read_text("utf8")) if self.path.exists() else {}
        self.items = {
            **self.defaults,
            **{k: Recipe(**v) for k, v in data.get("items", {}).items()},
        }
        self.hidden = set(data.get("hidden", [])) & self.defaults.keys()
        self.stars = set(data.get("stars", old_stars)) & self.items.keys()

    def save(self):
        write(
            self.path,
            dict(
                items={
                    k: asdict(v)
                    for k, v in self.items.items()
                    if k not in self.defaults
                },
                hidden=sorted(self.hidden),
                stars=sorted(self.stars),
            ),
        )

    def put(self, r, key=None):
        if key is None:
            key = uuid.uuid4().hex
        if key in self.defaults:
            raise ValueError("Save a copy of a supplied recipe")
        self.items[key] = r
        self.save()
        return key

    def remove(self, key):
        if key in self.defaults:
            self.hidden.add(key)
        else:
            self.items.pop(key)
            self.stars.discard(key)
        self.save()

    def export(self, path, ids):
        write(path, {"costumes": 2, "recipes": [asdict(self.items[k]) for k in ids]})

    def load(self, path):
        if Path(path).stat().st_size > 16000000:
            raise ValueError("File too large")
        data = json.loads(Path(path).read_text("utf8"))
        if (
            not isinstance(data, dict)
            or data.get("costumes") != 2
            or not isinstance(data.get("recipes"), list)
            or not data["recipes"]
        ):
            raise ValueError("Select a Costume Department v2 recipe file.")
        batch = {uuid.uuid4().hex: Recipe(**r) for r in data["recipes"]}
        self.items.update(batch)
        self.save()
        return next(iter(batch))
