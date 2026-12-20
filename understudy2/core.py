"""Local image operations; no network or ML dependencies."""

from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
import json
import zipfile
from PIL import Image, ImageOps, ImageEnhance, ImageFilter


def load_image(path):
    with Image.open(path) as im:
        rgba = ImageOps.exif_transpose(im).convert("RGBA")
        background = Image.new("RGBA", rgba.size, "white")
        return Image.alpha_composite(background, rgba).convert("RGB")


def adjust(im, threshold=None, contrast=100, brightness=100):
    result = ImageEnhance.Brightness(im).enhance(brightness / 100)
    result = ImageEnhance.Contrast(result).enhance(contrast / 100)
    if threshold is not None:
        result = (
            result.convert("L")
            .point(lambda p: 0 if p < threshold else 255)
            .convert("RGB")
        )
    return result


def transform(im, key):
    operations = {
        "invert": lambda: ImageOps.invert(im.convert("RGB")),
        "mirror": lambda: ImageOps.mirror(im),
        "rotate": lambda: im.transpose(Image.Transpose.ROTATE_270),
        "bold": lambda: im.filter(ImageFilter.MinFilter(3)),
        "thin": lambda: im.filter(ImageFilter.MaxFilter(3)),
    }
    if key == "crop":
        bounds = (
            ImageOps.invert(im.convert("L"))
            .point(lambda p: 255 if p > 25 else 0)
            .getbbox()
        )
        return im.crop(bounds) if bounds else im.copy()
    return operations[key]()


def print_image(im, width, height, dpi=300, margin=0.15):
    if min(width, height) <= 2 * margin:
        raise ValueError("Page size must exceed margins.")
    page = Image.new("RGB", (round(width * dpi), round(height * dpi)), "white")
    fitted = ImageOps.contain(
        im.convert("RGB"),
        (round((width - 2 * margin) * dpi), round((height - 2 * margin) * dpi)),
        Image.Resampling.LANCZOS,
    )
    page.paste(
        fitted, ((page.width - fitted.width) // 2, (page.height - fitted.height) // 2)
    )
    return page


def export_pdf(im, path, width, height):
    print_image(im, width, height).save(path, "PDF", resolution=300.0)


@dataclass
class Project:
    name: str = "Untitled"
    photo: Image.Image | None = None
    stencil: Image.Image | None = None
    undo_stack: list = field(default_factory=list)
    redo_stack: list = field(default_factory=list)

    def change(self, image):
        self.undo_stack.append(self.stencil)
        self.undo_stack = self.undo_stack[-12:]
        self.stencil = image
        self.redo_stack.clear()

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self.stencil)
            self.stencil = self.undo_stack.pop()

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.stencil)
            self.stencil = self.redo_stack.pop()

    def save(self, path):
        path = Path(path)
        tmp = path.with_name(path.name + ".tmp")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("project.json", json.dumps({"version": 1, "name": self.name}))
            for key in ("photo", "stencil"):
                im = getattr(self, key)
                if im is not None:
                    stream = BytesIO()
                    im.save(stream, "PNG")
                    z.writestr(key + ".png", stream.getvalue())
        tmp.replace(path)

    @classmethod
    def read(cls, path):
        with zipfile.ZipFile(path) as z:
            data = json.loads(z.read("project.json"))
            if data.get("version") != 1:
                raise ValueError("Unsupported project version.")
            project = cls(data["name"])
            for key in ("photo", "stencil"):
                if key + ".png" in z.namelist():
                    with Image.open(BytesIO(z.read(key + ".png"))) as im:
                        setattr(project, key, im.convert("RGB"))
            return project
