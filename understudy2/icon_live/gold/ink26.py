"""Portrait fidelity: preserve actual faint facial strokes in the illustration.

No new face synthesis or geometry warping. Existing Intelligent ink remains
unchanged. The small recovery is limited to verified drawing maps when present.
"""
import numpy as np
from PIL import Image,ImageFilter
from .ink22 import finish as intelligent,_mapped,fields,_ridges,_a,_blur

MODE="Portrait fidelity"
def finish(image,threshold=128,portrait=False,record=None,detail=70,info=None):
    if not 0<=detail<=100:raise ValueError("Detail must be 0–100.")
    base=intelligent(image,threshold,portrait,record)
    subject=(record or {}).get("settings",{}).get("subject18")
    if not (portrait or subject=="Portraits") or detail==0:
        return base
    w,h=image.size
    pts,status,complete=_mapped(image,record)
    # Without a verified map, protect thin strokes with restrained global
    # recovery. No guessed facial geometry or added features.
    if pts:
        face,feature,head,_=fields((w,h),pts)
        domain=np.maximum(feature,.65*face)
        if not complete:domain=np.maximum(domain,.28)
    else:
        domain=np.full((h,w),.48,dtype=np.float32)
    a=_a(image.convert('L'))
    d,l=_ridges(a,1)
    d2,l2=_ridges(_blur(a,.45),2)
    dark=np.maximum(d,d2)
    light=np.maximum(l,l2)
    # Preserve thin intermediate-tone ridges when their neighborhood supports
    # them. Do not flood fill gray areas or erase black cores.
    high=_a(image.convert('L').filter(ImageFilter.MaxFilter(5)))
    low=_a(image.convert('L').filter(ImageFilter.MinFilter(5)))
    amount=detail/100
    darker=(a>12)&(a<min(235,threshold+74))&(dark>13)&(high-a>19)&(high>150)
    lighter=(a<243)&(a>max(16,threshold-74))&(light>13)&(a-low>19)&(low<105)
    ds=(dark/40+np.clip((high-a)/100,0,1)) * domain * amount
    ls=(light/40+np.clip((a-low)/100,0,1)) * domain * amount
    # Only accept high-confidence line evidence; overlap resolves to stronger
    # evidence. Core black and white are never overwritten.
    black=darker&(ds>.48)&((~lighter)|(ds>=ls))
    white=lighter&(ls>.48)&((~darker)|(ls>ds))
    # Resize evidence with bicubic filtering and a majority cutoff so isolated
    # one-pixel details survive without square nearest-neighbor artifacts.
    out=base.convert('L')
    for selection,ink in ((black,0),(white,255)):
        mask=Image.fromarray(selection.astype(np.uint8)*255).resize(out.size,Image.Resampling.BICUBIC).point(lambda x:255 if x>=145 else 0)
        # Only apply where original source is not the opposite solid core.
        core=Image.fromarray(((a<245) if ink==0 else (a>10)).astype(np.uint8)*255).resize(out.size,Image.Resampling.NEAREST)
        from PIL import ImageChops
        out.paste(ink,(0,0,*out.size),ImageChops.multiply(mask,core))
    if info is not None:
        info.update(mode=MODE,mapped_faces=len(pts),map_status=status,complete_face_map=complete,
                    rescued_dark_pixels=int(black.sum()),rescued_white_pixels=int(white.sum()),source="active illustration only")
    return out.convert('RGB')
