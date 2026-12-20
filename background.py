from PIL import Image
from rembg import remove, new_session


print("Loading AI model...")

session = new_session("u2net")

image = Image.open("input/baby.png")

image = image.crop((0, 414, image.width, 1634))

print("Removing Banjo's background...")

result = remove(image, session=session)

result.save("output/banjo_isolated_quality.png")

result.show()

print("Banjo has been liberated!")