import cv2
import numpy as np
from PIL import Image

image = Image.open("output/banjo_isolated_quality.png").convert("RGBA")

cropped = image.crop(image.getchannel("A").getbbox())

background = Image.new("RGB", cropped.size, "white")
background.paste(cropped, mask=cropped.getchannel("A"))

grayscale = background.convert("L")

pixels = np.array(grayscale)

smoothed = cv2.bilateralFilter(pixels, 9, 75, 75)

edges = cv2.Canny(smoothed, 50, 150)

result = Image.fromarray(edges)

result.save("output/banjo_smoothed_edges.png")
result.show()