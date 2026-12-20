import onnxruntime as ort
import numpy as np
from PIL import Image


# AI MODELS AND RESOLUTIONS

models = ["contour", "anime", "opensketch"]
resolutions = [384, 512, 768]


# LOAD BANJO

image = Image.open("output/banjo_isolated_quality.png").convert("RGBA")


# AUTOMATIC CROPPING

bounding_box = image.getchannel("A").getbbox()
cropped = image.crop(bounding_box)


# WHITE BACKGROUND

background = Image.new("RGB", cropped.size, "white")
background.paste(cropped, mask=cropped.getchannel("A"))


# GENERATE ALL STYLES

for model in models:

    print(f"Loading {model} model...")

    session = ort.InferenceSession(
        f"models/{model}.onnx",
        providers=["CPUExecutionProvider"]
    )

    for resolution in resolutions:

        print(f"Generating {model} at {resolution}px...")

        # COPY AND RESIZE IMAGE

        resized = background.copy()
        resized.thumbnail((resolution, resolution))

        # PREPARE IMAGE FOR AI

        pixels = np.array(resized, dtype=np.float32) / 255.0
        pixels = pixels.transpose(2, 0, 1)
        pixels = np.expand_dims(pixels, axis=0)

        # GENERATE LINE ART

        output = session.run(["lines"], {"image": pixels})[0]

        # CONVERT BACK TO IMAGE

        drawing = output[0, 0]
        drawing = np.clip(drawing * 255, 0, 255).astype(np.uint8)

        result = Image.fromarray(drawing)

        # SAVE IMAGE

        result.save(f"output/{model}_{resolution}.png")

        print(f"Successfully generated {model}_{resolution}.png!")

    del session


print("All nine Banjos have been generated!")