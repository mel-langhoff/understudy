"""Conservative framing hint for photos already isolated on white.

This is NOT a subject mask: never use it to erase pixels. Bounds include
everything that is not near-white, even disconnected accessories.
"""
import numpy as np
from PIL import Image

def white_bounds(photo):
    w,h=photo.size
    if min(w,h)<64:
        return None
    # Downsample for a cheap confidence check, then find full-resolution bounds.
    small=photo.convert('RGB')
    small.thumbnail((512,512),Image.Resampling.BOX)
    a=np.asarray(small)
    white=a.min(axis=2)>=245
    strip=max(1,round(min(white.shape)*.025))
    sides=(white[:strip].mean(),white[-strip:].mean(),
           white[:,:strip].mean(),white[:,-strip:].mean())
    if sum(v>=.985 for v in sides)<3 or white.mean()<.28:
        return None
    # A continuous visible border on at least three sides and a substantial
    # empty margin are required. Do not guess foreground in an ordinary scene.
    full=np.asarray(photo.convert('RGB'))
    foreground=full.min(axis=2)<245
    yy=np.flatnonzero(foreground.any(axis=1))
    xx=np.flatnonzero(foreground.any(axis=0))
    if not len(xx) or not len(yy) or foreground.mean()<.018:
        return None
    l,t,r,b=int(xx[0]),int(yy[0]),int(xx[-1]+1),int(yy[-1]+1)
    if (r-l)*(b-t)>.89*w*h:
        return None
    # Keep a buffer for pale contours and existing soft cutout edges.
    pad=max(2,round(max(w,h)*.012))
    return max(0,l-pad),max(0,t-pad),min(w,r+pad),min(h,b+pad)
