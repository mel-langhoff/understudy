from PIL import Image, ImageOps, ImageEnhance


# LOAD DRAWINGS

anime = Image.open("output/anime_512.png").convert("L")
sketch = Image.open("output/opensketch_768.png").convert("L")
contour = Image.open("output/contour_768.png").convert("L")


# MATCH IMAGE DIMENSIONS

anime = anime.resize(contour.size, Image.Resampling.LANCZOS)


# BLEND DRAWINGS

hybrid = Image.blend(anime, sketch, 0.25 / 0.85)
hybrid = Image.blend(hybrid, contour, 0.15)


# SAVE ORIGINAL HYBRID

hybrid.save("output/hybrid.png")


# ENHANCE CONTRAST

enhanced = ImageEnhance.Contrast(hybrid).enhance(1.5)

enhanced.save("output/hybrid_enhanced.png")


# PURPLE AND WHITE VERSION

purple = ImageOps.colorize(
    enhanced,
    black="#720078",
    white="#FFFFFF"
)

purple.save("output/hybrid_purple.png")

purple.show()

print("Hybrid stencil generated!")