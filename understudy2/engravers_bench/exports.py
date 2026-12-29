"""Explicit binary print/export; analysis colors stay in separate files."""
from pathlib import Path
from dataclasses import asdict
import io,json,os,tempfile,zipfile,zlib
import numpy as np
from .analysis import image_of,overlay,layer_map
from .geometry import print_page,calibration_page

def pdf_bytes(page,dpi):
    """Lossless, one-bit PDF image at exact media dimensions; no JPEG artifacts."""
    from PIL import Image
    if dpi<=0:raise ValueError("Invalid DPI.")
    one=page.convert("L").point(lambda v:255 if v>=128 else 0,mode="1")
    w,h=one.size
    # Pillow packs rows MSB-first, 1=white. The PDF image uses the same polarity.
    data=zlib.compress(one.tobytes(),6)
    pw,ph=w*72/dpi,h*72/dpi
    content=f"q {pw:.9f} 0 0 {ph:.9f} 0 0 cm /Im0 Do Q".encode("ascii")
    objects=[
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pw:.9f} {ph:.9f}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>".encode(),
        f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace /DeviceGray /BitsPerComponent 1 /Filter /FlateDecode /Length {len(data)} >>\nstream\n".encode()+data+b"\nendstream",
        f"<< /Length {len(content)} >>\nstream\n".encode()+content+b"\nendstream",
    ]
    out=io.BytesIO();out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n");offsets=[0]
    for i,obj in enumerate(objects,1):
        offsets.append(out.tell());out.write(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    start=out.tell();out.write(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for n in offsets[1:]:out.write(f"{n:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
    return out.getvalue()

def png_bytes(image):
    f=io.BytesIO();image.save(f,"PNG");return f.getvalue()

def svg_text(ink,fit,mirror=False):
    """Exact raster-cell union as vector rectangles, not a smooth traced path."""
    ink=np.asarray(ink,bool)
    if ink.shape!=(fit.source_size[1],fit.source_size[0]):raise ValueError("Geometry mismatch.")
    if mirror:ink=ink[:,::-1]
    h,w=ink.shape; mmx,mmy=fit.artwork_mm
    # Merge equal runs vertically into rectangles. No embedded raster.
    active={};paths=[]
    def emit(key,start,end):
        x,u=key;paths.append(f"M{x} {start}H{u}V{end}H{x}Z")
    for y,row in enumerate(ink):
        e=np.flatnonzero(np.diff(np.r_[False,row,False]))
        now={(int(a),int(b)) for a,b in zip(e[::2],e[1::2])}
        for key in sorted(set(active)-now):emit(key,active.pop(key),y)
        for key in now:
            if key not in active:active[key]=y
    for key,start in sorted(active.items()):emit(key,start,h)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{mmx:.6f}mm" height="{mmy:.6f}mm" viewBox="0 0 {w} {h}">'
            f'<path fill="#000000" d="{" ".join(paths)}"/></svg>')

def make_report(result,fit,burr=None,mirror=False):
    report=result.report()
    report.update(page_inches=[fit.width_in,fit.height_in],margin_inches=fit.margin_in,
                  print_dpi=fit.dpi,mirror_print=bool(mirror),
                  inventory_burr=asdict(burr) if burr else None,
                  source_pixel_dimensions=list(fit.source_size))
    return report

def export_bundle(path,black,result,fit,burr=None,mirror=False):
    path=Path(path)
    if black.shape!=result.ink.shape or not np.array_equal(result.ink,~black if result.engraved_white else black):
        raise ValueError("Run analysis again for the current stencil.")
    page=print_page(image_of(black),fit,mirror)
    report=make_report(result,fit,burr,mirror)
    report["print_polarity"]="The stencil and print are the actual black/white working proof; the analysis layers mark selected engraving polarity."
    report["vector_note"]="SVG is a pixel-faithful vector of the black transfer stencil at the fitted artwork dimensions, not a smooth curve trace."
    fd,tmp=tempfile.mkstemp(prefix=".bench-",dir=path.parent);os.close(fd)
    try:
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("stencil.png",png_bytes(image_of(black)))
            z.writestr("print-at-100-percent.pdf",pdf_bytes(page,fit.dpi))
            z.writestr("calibration.pdf",pdf_bytes(calibration_page(fit.dpi),fit.dpi))
            z.writestr("burr-fit-overlay.png",png_bytes(overlay(result)))
            z.writestr("engraving-map.png",png_bytes(layer_map(result)))
            for n,mask in (("contour-band",result.contours),("solid-interior",result.fills),
                           ("fine-ink-risk",result.narrow_ink),("white-space-risk",result.narrow_gap)):
                z.writestr(f"layers/{n}.png",png_bytes(image_of(mask)))
            z.writestr("stencil.svg",svg_text(black,fit,mirror))
            z.writestr("report.json",json.dumps(report,ensure_ascii=False,indent=2))
            z.writestr("READ-ME.txt","Print the PDF at actual size (100%), not fit to page. Use the calibration PDF to check scale.\nThe colored images are advisory and are NOT transfer stencils. Layer PNGs share the original canvas coordinates; they show geometric bands, not hand-drawn semantic paths.\nOnly the print PDF and SVG are mirrored when selected; PNGs and map layers keep original editing orientation.\n")
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:raise ValueError("Corrupt export.")
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)
    return report
