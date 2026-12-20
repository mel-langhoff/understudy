import tkinter as tk
from tkinter import filedialog
from pathlib import Path

import numpy as np
import onnxruntime as ort

from PIL import Image, ImageOps, ImageEnhance
from rembg import remove, new_session


# CHOOSE PHOTOGRAPH

root = tk.Tk()
root.withdraw()

file_path = filedialog.askopenfilename(
    title="Understudy — Choose Your Photograph",
    filetypes=[
        ("Image Files", "*.jpg *.jpeg *.png *.webp *.bmp"),
        ("All Files", "*.*")
    ]
)

root.destroy()

if not file_path:
    print("No photograph selected.")
    raise SystemExit


# CREATE PROJECT FOLDER

name = Path(file_path).stem

project = Path("output") / name
project.mkdir(parents=True, exist_ok=True)


# OPEN PHOTOGRAPH

image = ImageOps.exif_transpose(Image.open(file_path))


# REMOVE BACKGROUND

print("Removing background...")

session = new_session("u2net")
isolated = remove(image, session=session)

isolated.save(project / "isolated.png")

del session


# AUTOMATIC CROP

bounding_box = isolated.getchannel("A").getbbox()

if bounding_box is None:
    raise ValueError("No subject detected.")

cropped = isolated.crop(bounding_box)


# WHITE BACKGROUND

background = Image.new("RGB", cropped.size, "white")
background.paste(cropped, mask=cropped.getchannel("A"))

background.save(project / "original_cropped.png")


# AI DRAWING FUNCTION

def generate_drawing(image, model, resolution):

    session = ort.InferenceSession(
        f"models/{model}.onnx",
        providers=["CPUExecutionProvider"]
    )

    resized = image.copy()
    resized.thumbnail((resolution, resolution))

    width, height = resized.size

    padded_width = (width + 7) // 8 * 8
    padded_height = (height + 7) // 8 * 8

    padded = Image.new(
        "RGB",
        (padded_width, padded_height),
        "white"
    )

    padded.paste(resized, (0, 0))

    pixels = np.array(padded, dtype=np.float32) / 255.0
    pixels = pixels.transpose(2, 0, 1)
    pixels = np.expand_dims(pixels, axis=0)

    output = session.run(["lines"], {"image": pixels})[0]

    drawing = output[0, 0]
    drawing = np.clip(drawing * 255, 0, 255).astype(np.uint8)

    result = Image.fromarray(drawing)

    return result.crop((0, 0, width, height))


# GENERATE AI STYLES

models = ["contour", "anime", "opensketch"]
resolutions = [384, 512, 768]

drawings = {}

for model in models:
    for resolution in resolutions:

        print(f"Generating {model} at {resolution}px...")

        drawing = generate_drawing(
            background,
            model,
            resolution
        )

        drawings[(model, resolution)] = drawing

        drawing.save(
            project / f"{model}_{resolution}.png"
        )


# GENERATE HYBRID STENCIL

print("Creating hybrid stencil...")

anime = drawings[("anime", 512)]
sketch = drawings[("opensketch", 768)]
contour = drawings[("contour", 768)]

anime = anime.resize(
    contour.size,
    Image.Resampling.LANCZOS
)

hybrid = Image.blend(anime, sketch, 0.25 / 0.85)
hybrid = Image.blend(hybrid, contour, 0.15)

hybrid.save(project / "hybrid.png")


# ENHANCE CONTRAST

enhanced = ImageEnhance.Contrast(hybrid).enhance(1.5)

enhanced.save(project / "hybrid_enhanced.png")


# PURPLE STENCIL

purple = ImageOps.colorize(
    enhanced,
    black="#720078",
    white="#FFFFFF"
)

purple.save(project / "hybrid_purple.png")


# STRICT BLACK AND WHITE STENCIL

stencil = enhanced.point(
    lambda pixel: 255 if pixel > 180 else 0
)

stencil.save(project / "stencil.png")


# STRICT PURPLE AND WHITE STENCIL

purple_stencil = ImageOps.colorize(
    stencil,
    black="#720078",
    white="#FFFFFF"
)

purple_stencil.save(project / "stencil_purple.png")


# DISPLAY RESULTS

purple_stencil.show()

print("Technically Art.")
print(f"All stencils saved to {project}")