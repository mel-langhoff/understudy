from PIL import Image, ImageOps, ImageEnhance

presets = {
    "soft": (1.1, 1.3, 4),
    "detailed": (1.0, 1.5, 3),
    "realistic": (1.0, 1.8, 3),
    "dramatic": (0.9, 2.0, 2),
    "bold": (1.1, 2.5, 2),
    "minimal": (1.0, 2.0, 1),
}

# LOAD ISOLATED BANJO

image = Image.open("output/banjo_isolated_quality.png").convert("RGBA")


# AUTOMATIC CROPPING

bounding_box = image.getchannel("A").getbbox()
cropped = image.crop(bounding_box)


# WHITE BACKGROUND

background = Image.new("RGB", cropped.size, "white")
background.paste(cropped, mask=cropped.getchannel("A"))


# GRAYSCALE

grayscale = background.convert("L")

for name, settings in presets.items():
    brightness, contrast, bits = settings

    brightened = ImageEnhance.Brightness(grayscale).enhance(brightness)
    contrasted = ImageEnhance.Contrast(brightened).enhance(contrast)
    posterized = ImageOps.posterize(contrasted, bits)
    stencil = ImageOps.autocontrast(posterized)

    stencil.save(f"output/banjo_stencil_{name}.png")

    print(f"Generated {name} stencil!")