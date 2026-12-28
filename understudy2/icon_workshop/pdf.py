"""Registered 1-bit PDF encoder reused from Fourth Wall 2.0."""
import zlib
import numpy as np
def pdf(images,w,h):
    # PDF grayscale 1-bit images, no antialiasing, exact shared physical page size.
    objs=[b"<< /Type /Catalog /Pages 2 0 R >>",b""]
    pages=[]
    for im in images:
        page=len(objs)+1;pages.append(page);img=page+1;content=page+2
        W,H=im.size;raw=np.packbits(np.asarray(im.convert("L"))>127,axis=1).tobytes();data=zlib.compress(raw)
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w*72:.5f} {h*72:.5f}] /Resources << /XObject << /Im {img} 0 R >> >> /Contents {content} 0 R >>".encode())
        objs.append(f"<< /Type /XObject /Subtype /Image /Width {W} /Height {H} /ColorSpace /DeviceGray /BitsPerComponent 1 /Interpolate false /Filter /FlateDecode /Length {len(data)} >>\nstream\n".encode()+data+b"\nendstream")
        s=f"q {w*72:.5f} 0 0 {h*72:.5f} 0 0 cm /Im Do Q".encode()
        objs.append(f"<< /Length {len(s)} >>\nstream\n".encode()+s+b"\nendstream")
    objs[1]=f"<< /Type /Pages /Count {len(pages)} /Kids [{' '.join(f'{p} 0 R' for p in pages)}] >>".encode()
    out=bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n");offset=[0]
    for i,obj in enumerate(objs,1):
        offset.append(len(out));out.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    pos=len(out);out.extend(f"xref\n0 {len(offset)}\n0000000000 65535 f \n".encode())
    for o in offset[1:]:out.extend(f"{o:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(offset)} /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n".encode());return bytes(out)
