"""Local session history, reversible selection, and explicit printable export."""
import json
from pathlib import Path
from PIL import Image,ImageOps
from .orchestrator import write

def history(root,source_sha):
    rows=[]
    for p in Path(root).glob("*/director.json"):
        try:
            d=json.loads(p.read_text("utf8"))
            if d.get("source_sha256")==source_sha:rows.append((p.parent,d))
        except (OSError,ValueError):continue
    return sorted(rows,key=lambda r:r[0].name)

def export(source,dest,width,height,mirror=False,dpi=300):
    if not (1<=width<=24 and 1<=height<=24 and dpi in (150,300,600)):raise ValueError("Print width/height 1–24 inches")
    with Image.open(source) as im:
        im=im.convert("L")
        im=ImageOps.contain(im,(round(width*dpi),round(height*dpi)),Image.Resampling.NEAREST)
        if mirror:im=ImageOps.mirror(im)
        page=Image.new("L",(round(width*dpi),round(height*dpi)),255)
        page.paste(im,((page.width-im.width)//2,(page.height-im.height)//2))
        if Path(dest).suffix.lower()==".pdf":
            histogram=page.histogram()
            if sum(histogram[1:255])==0:page=page.convert("1",dither=Image.Dither.NONE)
            page.save(dest,"PDF",resolution=dpi,**({} if page.mode=="1" else {"quality":100}))
        else:page.save(dest,dpi=(dpi,dpi))
    return dest
