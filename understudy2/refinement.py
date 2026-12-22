"""Full-resolution brush and framing operations, independent of Qt."""
from PIL import Image, ImageDraw, ImageFilter, ImageOps

SIZES = ("4 × 6", "6 × 4", "8 × 10", "8 × 14", "14 × 8", "10 × 16", "16 × 10")


def frame(image, size, margin):
    """Center visible content without stretching or trimming the original mask."""
    if size not in SIZES or not 0 <= margin <= 35:
        raise ValueError("Invalid framing settings.")
    box = image.getchannel("A").getbbox()
    if not box:
        raise ValueError("The entire subject is transparent. Restore some of it first.")
    w, h = map(int, size.split(" × "))
    # Keep the long side near the original resolution with a conservative memory cap.
    scale = max(1, min(4096, max(image.size)) // max(w, h))
    dimensions = w * scale, h * scale
    room = tuple(max(1, int(n * (100 - 2 * margin) / 100)) for n in dimensions)
    subject = image.crop(box)
    ratio = min(room[0]/subject.width, room[1]/subject.height)
    target = tuple(max(1, round(v * ratio)) for v in subject.size)
    subject = subject.resize(target, Image.Resampling.LANCZOS)
    out = Image.new("RGBA", dimensions)
    out.paste(subject, ((out.width - subject.width) // 2, (out.height - subject.height) // 2))
    return out


def clean(image, threshold, detail):
    """Threshold, optionally suppressing isolated specks and thin detail."""
    if not 1 <= threshold <= 255 or detail not in (0, 1, 2, 3):
        raise ValueError("Invalid cleanup settings.")
    gray = image.convert("L")
    if detail:
        gray = gray.filter(ImageFilter.GaussianBlur((0, .55, 1, 1.65)[detail]))
    return gray.point(lambda p: 0 if p < threshold else 255).convert("RGB")


class Brush:
    """Keep only changed regions for undo. Source edits affect the alpha mask."""
    def __init__(self, image, original=None):
        self.photo = original
        self.data = image.getchannel("A") if original is not None else image.convert("RGB")
        self.undo = []
        self.redo = []
        self.before = None
        self.bounds = None

    def image(self, box=None):
        data = self.data.crop(box) if box else self.data
        if self.photo is None:
            return data.copy() if box is None else data
        im = (self.photo.crop(box) if box else self.photo).convert("RGBA")
        im.putalpha(data)
        return im

    def begin(self):
        self.before = self.data.copy()
        self.bounds = None

    def line(self, a, b, diameter, white):
        x, y = a
        u, v = b
        r = diameter // 2
        d = ImageDraw.Draw(self.data)
        color = 255 if white else 0
        if self.photo is None:
            color = (color,) * 3
        d.line([a, b], fill=color, width=diameter)
        for i, j in (a, b):
            if diameter == 1:
                d.point((i, j), fill=color)
            else:
                d.ellipse((i-r, j-r, i-r+diameter-1, j-r+diameter-1), fill=color)
        rect = (max(0, min(x,u)-r-2), max(0, min(y,v)-r-2),
                min(self.data.width, max(x,u)+r+3), min(self.data.height, max(y,v)+r+3))
        if rect[0] >= rect[2] or rect[1] >= rect[3]:
            return None
        if self.bounds is None:
            self.bounds = rect
        else:
            self.bounds = tuple(f(i,j) for f,i,j in zip((min,min,max,max), self.bounds, rect))
        return rect

    def finish(self):
        if self.before is not None and self.bounds:
            self.undo.append((self.bounds, self.before.crop(self.bounds)))
            self.redo.clear()
            used = 0
            for n, (_, im) in enumerate(reversed(self.undo)):
                used += im.width * im.height * len(im.getbands())
                if n and (used > 96*1024*1024 or n >= 50):
                    del self.undo[:-n]
                    break
        self.before = self.bounds = None

    def replace(self, image):
        self.begin()
        self.bounds = (0, 0, *self.data.size)
        self.data = image.copy()
        self.finish()

    def step(self, backwards=True):
        self.finish()
        src, dst = (self.undo, self.redo) if backwards else (self.redo, self.undo)
        if src:
            box, old = src.pop()
            dst.append((box, self.data.crop(box)))
            self.data.paste(old, box)
