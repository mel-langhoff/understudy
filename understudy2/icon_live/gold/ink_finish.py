"""CPU stencil finishing. No network, inference or extra model dependencies."""
from PIL import Image,ImageFilter
import numpy as np

def despeckle(black):
    # Only trace very small 8-connected islands. A pixel with >2 neighbors
    # already belongs to a component larger than the removal budget.
    H,W=black.shape
    pad=np.pad(black,1)
    count=sum(pad[y:y+H,x:x+W].astype('uint8') for y in range(3) for x in range(3))
    small=black & (count<=3)
    cleaned=black.copy()
    visited=set()
    ys,xs=np.nonzero(small)
    if len(xs)>45000: # high-frequency art: do not spend seconds tracing dots
        return cleaned
    for x,y in zip(xs.tolist(),ys.tolist()):
        if (x,y) in visited:continue
        group={(x,y)}; stack=[(x,y)]
        while stack and len(group)<=3:
            i,j=stack.pop()
            for v in range(j-1,j+2):
                for u in range(i-1,i+2):
                    if pad[v+1,u+1] and (u,v) not in group:
                        group.add((u,v));stack.append((u,v))
        visited.update(group)
        if len(group)<=3:
            for u,v in group:cleaned[v,u]=False
    return cleaned

def render(im,threshold=128,mode='Balanced',scale=3):
    if mode not in ('Fine','Balanced','Bold'):raise ValueError('Unknown finish')
    if not 1<=threshold<=254 or scale not in (1,2,3,4):raise ValueError('Invalid threshold or scale')
    gray=im.convert('L')
    if max(gray.size)>4096 or gray.width*gray.height*scale*scale>20000000:
        raise ValueError('Use a smaller source or lower scale for this CPU proof.')
    a=np.asarray(gray)
    dark=a<threshold
    clean=dark if mode=='Fine' else despeckle(dark)
    # Retain gray edge information from the artist's raw candidate.
    values=np.where(dark & ~clean,255,a).astype('uint8')
    src=Image.fromarray(values)
    # Mild native-scale averaging reduces stair steps before resampling.
    soft=np.asarray(src.filter(ImageFilter.GaussianBlur(.54)),dtype='float32')
    base=values.astype('float32')
    weight=.26 if mode=="Fine" else .50
    field=(1-weight)*base+weight*soft
    # Keep confident dark ridges and white holes on the right side of the cutoff.
    field=np.where(clean & (base<=threshold-25),np.minimum(field,threshold-32),field)
    field=np.where((~clean)&(base>=threshold+25),np.maximum(field,threshold+32),field)
    if mode!='Fine':
        # At a broad edge, both colors have a solid interior nearby.
        # Near isolated fine strokes or catchlights keep the small kernel.
        wide_ink=src.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(5))
        wide_white=src.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(5))
        edge=(np.asarray(wide_ink)<60)&(np.asarray(wide_white)>195)
        large=np.asarray(src.filter(ImageFilter.GaussianBlur(1.04)),dtype='float32')
        field=np.where(edge,large*.83+field*.17,field)
    field=Image.fromarray(np.clip(field,0,255).astype('uint8'))
    size=tuple(v*scale for v in src.size)
    out=field.resize(size,Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(.20*scale))
    level=max(1,min(254,threshold+{'Fine':-4,'Balanced':0,'Bold':14}[mode]))
    binary=out.point(lambda v:0 if v<level else 255)
    # Keep native line centers and white highlight centers in the enlarged proof.
    if scale>=3:
        high=np.array(binary);centers=high[scale//2::scale,scale//2::scale]
        centers[clean & (base<threshold-42) & (np.asarray(field)<threshold)]=0
        centers[(~clean)&(base>threshold+42)&(np.asarray(field)>=threshold)]=255
        binary=Image.fromarray(high)
    return binary.convert('RGB')
