"""Local image operations; no network or ML dependencies."""

from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
import json
import zipfile
from PIL import Image, ImageOps, ImageEnhance, ImageFilter, ImageDraw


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
    isolated_photo: Image.Image | None = None
    use_isolated: bool = False

    manual_only: bool = False
    auto_frame: bool = False
    frame_margin: int = 8
    frame_size: str = "4 × 6"

    def framed_photo(self):
        from .refinement import frame
        if self.auto_frame:
            return frame(self.isolated_photo, self.frame_size, self.frame_margin)
        return self.isolated_photo

    def set_photo(self, photo):
        self.manual_only = False
        self.auto_frame = False
        self.photo = photo
        self.isolated_photo = None
        self.use_isolated = False

    def set_isolated(self, image):
        from .background_worker import validate_isolated
        if self.photo is None:
            raise ValueError("No source photograph.")
        self.isolated_photo = validate_isolated(self.photo, image).copy()
        self.use_isolated = True

    def generation_photo(self):
        if self.use_isolated and self.isolated_photo is not None:
            # Never expose invisible RGB pixels in the source to FLUX.
            cutout = self.framed_photo()
            white = Image.new("RGBA", cutout.size, "white")
            return Image.alpha_composite(white, cutout).convert("RGB")
        return self.photo.copy() if self.photo is not None else None

    def source_preview(self):
        if not self.use_isolated or self.isolated_photo is None:
            return self.photo
        # Checkered transparency is a display convention, not part of the stencil.
        im = self.framed_photo().copy()
        im.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", im.size, "#eeeeee")
        draw = ImageDraw.Draw(canvas)
        tile = max(8, min(im.size) // 32)
        for y in range(0, im.height, tile):
            for x in range(0, im.width, tile):
                if (x // tile + y // tile) % 2:
                    draw.rectangle((x, y, x + tile - 1, y + tile - 1), fill="#bfc2c6")
        return Image.alpha_composite(canvas, im).convert("RGB")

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
            z.writestr("project.json", json.dumps({"version": 1, "name": self.name, "use_isolated": self.use_isolated, "manual_only": self.manual_only, "auto_frame": self.auto_frame, "frame_margin": self.frame_margin, "frame_size": self.frame_size}))
            for key in ("photo", "stencil", "isolated_photo"):
                im = getattr(self, key)
                if im is not None:
                    stream = BytesIO()
                    im.save(stream, "PNG")
                    z.writestr(key + ".png", stream.getvalue())
            for stack_name in ("undo_stack", "redo_stack"):
                stack = getattr(self, stack_name)[-12:]
                z.writestr(stack_name + ".json", json.dumps([im is not None for im in stack]))
                for idx, im in enumerate(stack):
                    if im is not None:
                        stream = BytesIO()
                        im.save(stream, "PNG")
                        z.writestr(f"{stack_name}/{idx}.png", stream.getvalue())
        tmp.replace(path)

    @classmethod
    def read(cls, path):
        with zipfile.ZipFile(path) as z:
            data = json.loads(z.read("project.json"))
            if data.get("version") != 1:
                raise ValueError("Unsupported project version.")
            project = cls(data["name"])
            from .refinement import SIZES
            project.manual_only = bool(data.get("manual_only", False))
            project.auto_frame = bool(data.get("auto_frame", False))
            project.frame_margin = max(0, min(35, int(data.get("frame_margin", 8))))
            if data.get("frame_size") in SIZES:
                project.frame_size = data["frame_size"]
            for key in ("photo", "stencil", "isolated_photo"):
                if key + ".png" in z.namelist():
                    with Image.open(BytesIO(z.read(key + ".png"))) as im:
                        setattr(project, key, im.convert("RGBA" if key == "isolated_photo" else "RGB"))
            if project.isolated_photo is not None:
                project.set_isolated(project.isolated_photo)
                project.use_isolated = bool(data.get("use_isolated", False))
            for stack_name in ("undo_stack", "redo_stack"):
                if stack_name + ".json" in z.namelist():
                    entries = json.loads(z.read(stack_name + ".json"))
                    if not isinstance(entries,list) or len(entries)>12:
                        raise ValueError("Invalid project edit history.")
                    stack = []
                    for idx, present in enumerate(entries):
                        if present:
                            with Image.open(BytesIO(z.read(f"{stack_name}/{idx}.png"))) as im:
                                stack.append(im.convert("RGB"))
                        else:
                            stack.append(None)
                    setattr(project,stack_name,stack)
            return project
