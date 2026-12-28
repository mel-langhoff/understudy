import json,csv,io
from .core import atomic_zip,png,binary,print_image
from .toolroom import analyze,coupon
from .pdf import pdf

def export(doc,tools,path):
    overlay,stats=analyze(doc,tools);page=print_image(doc)
    def write(z):
        png(z,"working-stencil.png",binary(doc.ink))
        png(z,"original-stencil.png",binary(doc.baseline))
        png(z,"glass-preview.png",doc.proof(doc.material))
        png(z,"toolroom-overlay.png",overlay)
        png(z,"print/stencil.png",page,300)
        z.writestr("print/stencil.pdf",pdf([page],doc.width,doc.height))
        z.writestr("toolroom.json",json.dumps(stats,indent=2))
        stream=io.StringIO();cw=csv.DictWriter(stream,fieldnames=["name","pixels","minimum","maximum","gap"]);cw.writeheader();cw.writerows(stats["assignments"]);z.writestr("toolroom.csv",stream.getvalue())
        z.writestr("print/README.txt","Print PDF at actual size (100%). Preview is an illustration. Tool assignments are advisory, based on your measured marks. Native working stencil is unmirrored; print file follows mirror setting.\n")
    atomic_zip(path,write)
def export_coupon(path):
    im,w,h,steps=coupon()
    def write(z):
        png(z,"calibration.png",im,600);z.writestr("calibration.pdf",pdf([im],w,h))
        z.writestr("instructions.txt","Print at 100% actual size; verify bottom bar measures 25.4 mm. Rows top to bottom (mm, nominal; quantized to 600 DPI): "+", ".join(map(str,steps))+". Left: line width. Right: gap between black rectangles. Use your normal engraving process and measure resulting marks on representative scrap. Record repeatable min/max marks and smallest reliable clear gap, not burr diameter. Blank calibration means no recommendation.\n")
    atomic_zip(path,write)
