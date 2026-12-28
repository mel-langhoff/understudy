"""A local editable inventory. Nominal head size is not a contact-width measurement."""
from dataclasses import dataclass, asdict
from pathlib import Path
import json, math, os, tempfile, uuid

DEFAULT_PATH = Path.home() / ".understudy" / "tool-chest.json"
TAPER_SIZES = (0.5, 0.8, 1.0, 1.2, 1.5, 1.8, 2.0, 2.5, 3.0, 4.0)
SHAPES = ("Taper", "Ball", "Cone", "Cylinder", "Flame", "Wheel", "Other")

@dataclass(frozen=True)
class Burr:
    id: str
    name: str
    brand: str
    shape: str
    nominal_mm: float | None
    contact_mm: float | None = None
    shank_mm: float | None = None
    notes: str = ""

    def __post_init__(self):
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("A burr requires an ID.")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Enter a burr name.")
        if not isinstance(self.brand, str) or not isinstance(self.notes, str):
            raise ValueError("Brand and notes must be text.")
        if self.shape not in SHAPES:
            raise ValueError("Choose the burr shape.")
        for value in (self.nominal_mm, self.contact_mm, self.shank_mm):
            if value is not None and (isinstance(value, bool) or
                    not isinstance(value, (int, float)) or
                    not math.isfinite(value) or value <= 0):
                raise ValueError("Dimensions must be positive millimeters, or unknown.")

    @property
    def working_mm(self):
        return self.contact_mm if self.contact_mm is not None else self.nominal_mm

    @property
    def width_basis(self):
        return "artist-calibrated contact width" if self.contact_mm is not None else "nominal diameter scenario (uncalibrated)"

    @property
    def label(self):
        n = f"{self.nominal_mm:g} mm" if self.nominal_mm is not None else "size unknown"
        c = f" / {self.contact_mm:g} mm contact" if self.contact_mm is not None else ""
        return f"{self.name} · {n}{c}"

def defaults():
    return [Burr(f"taper-{n:g}", "Diamond taper", "", "Taper", n, None, 2.35,
                 "Pictured tapered set. Labeled head size; effective contact width not measured.")
            for n in TAPER_SIZES]

def new_burr(name, brand, shape, nominal_mm, contact_mm=None, shank_mm=None, notes=""):
    return Burr(uuid.uuid4().hex, name.strip(), brand.strip(), shape, nominal_mm,
                contact_mm, shank_mm, notes.strip())

def load(path=DEFAULT_PATH):
    path=Path(path)
    if not path.exists():
        return defaults()
    data=json.loads(path.read_text("utf8"))
    if not isinstance(data,dict) or data.get("version") != 1 or not isinstance(data.get("burrs"),list):
        raise ValueError("Unrecognized Tool Chest file. Preserve it before making changes.")
    rows=[Burr(**r) for r in data["burrs"]]
    if len({b.id for b in rows})!=len(rows):
        raise ValueError("Tool Chest has duplicate IDs.")
    return rows

def save(rows, path=DEFAULT_PATH):
    rows=list(rows)
    if not all(isinstance(b,Burr) for b in rows) or len({b.id for b in rows})!=len(rows):
        raise ValueError("Invalid burr inventory.")
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".tool-chest-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf8") as f:
            json.dump({"version":1,"burrs":[asdict(b) for b in rows]},f,indent=2,ensure_ascii=False)
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)
