import onnxruntime as ort
import numpy as np
from PIL import Image


# LOAD AI MODEL

session = ort.InferenceSession(
    "models/contour.onnx",
    providers=["CPUExecutionProvider"]
)


# LOAD BANJO

image = Image.open("output/banjo_isolated_quality.png").convert("RGBA")


# AUTOMATIC CROP

cropped = image.crop(image.getchannel("A").getbbox())


# WHITE BACKGROUND

background = Image.new("RGB", cropped.size, "white")
background.paste(cropped, mask=cropped.getchannel("A"))


# RESIZE FOR PROCESSING

background.thumbnail((384, 384))


# PREPARE IMAGE FOR AI

pixels = np.array(background, dtype=np.float32) / 255.0

pixels = pixels.transpose(2, 0, 1)

pixels = np.expand_dims(pixels, axis=0)


# GENERATE LINE ART

print("Drawing Banjo...")

output = session.run(["lines"], {"image": pixels})[0]


# CONVERT BACK TO AN IMAGE

drawing = output[0, 0]

drawing = np.clip(drawing * 255, 0, 255).astype(np.uint8)

result = Image.fromarray(drawing)


# SAVE AND DISPLAY

result.save("output/banjo_ai_384.png")

result.show()

print("Banjo is technically art!")