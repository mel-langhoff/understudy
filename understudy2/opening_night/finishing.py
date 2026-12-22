"""Reversible, composited regional finishing edits (Pillow, no GPU)."""
from dataclasses import dataclass
from PIL import Image, ImageOps, ImageFilter, ImageEnhance, ImageDraw

def validate_box(box, size):
    if len(box) != 4 or any(type(n) is not int for n in box):
        raise ValueError("Select a rectangular region.")
    x,y,r,b = box
    if not(0 <= x < r <= size[0] and 0 <= y < b <= size[1]):
        raise ValueError("Selection is outside the canvas.")
    return box

@dataclass(frozen=True)
class Edit:
    name: str
    box: tuple
    operation: str
    amount: int = 128
    enabled: bool = True
    patch: Image.Image | None = None

def apply_edit(image, edit):
    if not edit.enabled:
        return image.copy()
    box = validate_box(edit.box, image.size)
    crop = image.crop(box).convert("RGB")
    op, amount = edit.operation, edit.amount
    if op == "Threshold":
        crop = crop.convert("L").point(lambda p: 0 if p < amount else 255).convert("RGB")
    elif op == "Lighten":
        crop = ImageEnhance.Brightness(crop).enhance(amount / 100)
    elif op == "Darken":
        crop = ImageEnhance.Brightness(crop).enhance(amount / 100)
    elif op in ("Thicken ink", "Thin ink"):
        n = max(1, min(5, amount))
        crop = crop.filter((ImageFilter.MinFilter if op == "Thicken ink" else ImageFilter.MaxFilter)(2*n+1))
    elif op in ("Erase to white", "Fill black"):
        crop = Image.new("RGB", crop.size, "white" if op == "Erase to white" else "black")
    elif op == "Clean speckles":
        crop = crop.filter(ImageFilter.MedianFilter(3))
    elif op == "AI replacement":
        if edit.patch is None: raise ValueError("No replacement image.")
        crop = edit.patch.convert("RGB").resize(crop.size, Image.Resampling.LANCZOS)
    else:
        raise ValueError("Unknown operation.")
    output = image.copy().convert("RGB")
    output.paste(crop, box[:2])
    return output

class LayerStack:
    def __init__(self, base):
        self.base = base.copy().convert("RGB")
        self.layers = []
        self._undo = []
        self._redo = []

    def _change(self, items):
        self._undo.append(self.layers[:])
        self._undo = self._undo[-24:]
        self.layers = items
        self._redo.clear()

    def append(self, edit):
        validate_box(edit.box, self.base.size)
        self._change(self.layers + [edit])

    def remove(self, i):
        self._change(self.layers[:i] + self.layers[i+1:])

    def toggle(self, i):
        from dataclasses import replace
        items = self.layers[:]
        items[i] = replace(items[i], enabled=not items[i].enabled)
        self._change(items)

    def move(self, i, delta):
        j = i + delta
        if 0 <= i < len(self.layers) and 0 <= j < len(self.layers):
            items = self.layers[:]
            items[i], items[j] = items[j], items[i]
            self._change(items)
            return j
        return i

    def undo(self):
        if self._undo:
            self._redo.append(self.layers)
            self.layers = self._undo.pop()

    def redo(self):
        if self._redo:
            self._undo.append(self.layers)
            self.layers = self._redo.pop()

    def render(self):
        image = self.base
        for edit in self.layers:
            image = apply_edit(image, edit)
        return image.copy()
