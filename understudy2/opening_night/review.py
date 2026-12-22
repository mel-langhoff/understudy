"""Transparent technical signals, not a facial similarity or aesthetic model."""
from PIL import ImageOps, ImageChops, ImageStat

def evaluate(image, source=None):
    rgb = image.convert("RGB")
    gray = rgb.convert("L")
    hist = gray.histogram()
    n = rgb.width * rgb.height
    ink = sum(hist[:128]) / n
    gray_fraction = sum(hist[16:240]) / n
    rgb_diff = ImageChops.difference(rgb.getchannel("R"), rgb.getchannel("G"))
    rgb_diff = ImageChops.lighter(rgb_diff, ImageChops.difference(rgb.getchannel("G"), rgb.getchannel("B")))
    color = sum(rgb_diff.histogram()[12:]) / n
    delta = None
    if source is not None:
        original = source.convert("RGB").resize((128,128))
        compare = rgb.resize((128,128))
        delta = sum(ImageStat.Stat(ImageChops.difference(compare,original)).mean) / (3*255)
    flags = []
    if ink <= 0.005 or ink >= 0.995: flags.append("Nearly blank or solid black")
    elif not 0.05 <= ink <= 0.65: flags.append("Very sparse or very heavy ink")
    if gray_fraction > .03: flags.append("Substantial grayscale: inspect before binary engraving")
    if color > .02: flags.append("Contains color")
    if delta is not None and delta < .025: flags.append("Looks nearly unchanged from source")
    score = max(0, 100 - 35*(ink <= .005 or ink >= .995) -
                15*(not .05 <= ink <= .65) - 25*(gray_fraction > .03) -
                15*(color > .02) - 30*(delta is not None and delta < .025))
    verdict = ("Not ready for the stage." if ink <= .005 or ink >= .995 else
               "An artistic choice, apparently." if delta is not None and delta < .025 else
               "Standing ovation." if score >= 90 else
               "A promising performance." if score >= 75 else "Back to rehearsal.")
    return dict(score=score, verdict=verdict, ink=round(ink,4), grayscale=round(gray_fraction,4),
                color=round(color,4), source_difference=None if delta is None else round(delta,4), warnings=flags)
