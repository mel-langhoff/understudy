"""Print a physical-size engraving template on one or several sheets."""
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageOps, ImageDraw

def sheets(image, width, height, *, paper=(8.5,11), dpi=300,
           margin=.35, overlap=.25, mirror=False, registration=True):
    if not 1 <= width <= 30 or not 1 <= height <= 30 or dpi not in (150,300):
        raise ValueError("Choose a 1–30 inch artwork at 150 or 300 DPI.")
    pw,ph = (round(v*dpi) for v in paper)
    m = round(margin*dpi)
    o = round(overlap*dpi)
    cw,ch = pw-2*m,ph-2*m
    if min(cw,ch) <= o or o < 0: raise ValueError("Invalid margins or overlap.")
    w,h = round(width*dpi),round(height*dpi)
    source = ImageOps.contain(image.convert("RGB"), (w,h), Image.Resampling.LANCZOS)
    if mirror: source = ImageOps.mirror(source)
    art = Image.new("RGB",(w,h),"white")
    art.paste(source,((w-source.width)//2,(h-source.height)//2))
    cols = max(1, math.ceil((w-o)/(cw-o)))
    rows = max(1, math.ceil((h-o)/(ch-o)))
    for row in range(rows):
        for col in range(cols):
            x,y = col*(cw-o),row*(ch-o)
            crop = art.crop((x,y,min(x+cw,w),min(y+ch,h)))
            page = Image.new("RGB",(pw,ph),"white")
            page.paste(crop,(m,m))
            d = ImageDraw.Draw(page)
            d.text((m, max(0,m//5)),f"Understudy | {width:g} x {height:g} in | Tile {row+1},{col+1} of {rows},{cols}",fill="black")
            if registration:
                # Marks in the margins, outside the artwork itself.
                for a,b,dx,dy in [(m,m,-1,-1),(m+crop.width,m,1,-1),
                                  (m,m+crop.height,-1,1),(m+crop.width,m+crop.height,1,1)]:
                    d.line((a+dx*2,b,a+dx*10,b),fill="black",width=2)
                    d.line((a,b+dy*2,a,b+dy*10),fill="black",width=2)
                # A one-inch scale on the bottom paper margin, independent of art size.
                y=ph-max(10,m//3)
                d.line((m,y,m+dpi,y),fill="black",width=2)
                d.line((m,y-4,m,y+4),fill="black",width=2)
                d.line((m+dpi,y-4,m+dpi,y+4),fill="black",width=2)
                d.text((m+dpi+8,y-7),"1 inch",fill="black")
            yield page

def export(image, path, width, height, **options):
    from tempfile import NamedTemporaryFile
    path = Path(path)
    pages = list(sheets(image,width,height,**options))
    if not pages: raise ValueError("No print pages.")
    with NamedTemporaryFile(dir=path.parent,suffix=".pdf",delete=False) as f: tmp=Path(f.name)
    try:
        pages[0].save(tmp, "PDF", save_all=True, append_images=pages[1:],
                      resolution=float(options.get("dpi",300)), quality=95)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
        for page in pages: page.close()
    return len(pages)
