from PIL import Image, ImageDraw


# GALLERY SETTINGS

models = ["contour", "anime", "opensketch"]
resolutions = [384, 512, 768]

cell_width = 400
cell_height = 450


# CREATE BLANK GALLERY

gallery = Image.new(
    "RGB",
    (cell_width * 3, cell_height * 3),
    "white"
)

draw = ImageDraw.Draw(gallery)


# ADD EACH DRAWING

for row, model in enumerate(models):
    for column, resolution in enumerate(resolutions):

        image = Image.open(
            f"output/{model}_{resolution}.png"
        )

        image.thumbnail((380, 400))

        x = column * cell_width
        y = row * cell_height

        centered_x = x + (cell_width - image.width) // 2

        gallery.paste(image, (centered_x, y + 35))

        draw.text(
            (x + 15, y + 10),
            f"{model.upper()} — {resolution}px",
            fill="purple",
            font_size=18
        )


# SAVE AND DISPLAY

gallery.save("output/style_gallery.png")

gallery.show()

print("Understudy style gallery generated!")