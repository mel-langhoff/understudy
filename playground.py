from PIL import Image, ImageOps, ImageEnhance


# PRESETS

presets = {
    "soft": (1.2, 0.8),
    "dramatic": (0.9, 2.0),
    "engraving": (1.3, 3.0),
    "unhinged": (2.0, 8.0),
    "majestic": (1.1, 1.8),
}


# FUNCTIONS

def enhance_image(image, brightness, contrast):
    brighter = ImageEnhance.Brightness(image).enhance(brightness)
    enhanced = ImageEnhance.Contrast(brighter).enhance(contrast)

    return enhanced


# ORIGINAL IMAGE

image = Image.open("input/original.jpg")


# GRAYSCALE

grayscale = image.convert("L")
grayscale.save("output/banjo_grayscale.png")


# INVERTED

inverted = ImageOps.invert(grayscale)
inverted.save("output/banjo_inverted.png")


# GENERATE ALL PRESETS

for name, settings in presets.items():
    brightness, contrast = settings
    result = enhance_image(grayscale, brightness, contrast)
    result.save(f"output/banjo_{name}.png")
    print(f"Successfully generated {name} Banjo!")
    
# POSTERIZATION

posterized = ImageOps.posterize(grayscale, 2)

posterized.save("output/banjo_posterized.png")
posterized.show()