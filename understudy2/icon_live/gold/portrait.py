"""Offline Icon Gold portrait composition and high-resolution two-ink finishing."""
from pathlib import Path
from PIL import Image,ImageOps,ImageFilter
import numpy as np

EXAMPLE=Path(__file__).with_name("engraving.webp")
DIRECTION=(
"Make one close, expressive, hand-cut black ink portrait of the subjects in image 1. "
"Keep the exact number of subjects, head angles, ages, facial contours, asymmetric expressions, eye openings, gaze, mouth corners and pose of image 1. "
"Use pure white skin. Shape each eye with a tapered upper lid, a distinct iris with a tiny white catchlight and a short lower lid accent. "
"Maintain each original lip contour and mouth opening or closure. Draw visible teeth only where present in the photograph. Use restrained nostril accents and delicate cheek curves. "
"Keep facial shadows sparse. Carve long directional white ribbons through flowing solid black locks, following the actual hairline. "
"Use clean weighted outer contours and a few bold curved shadow shapes on clothing. Omit room details. White paper, solid black ink only. "
"No airbrushing, gray shadows, hatching, makeup, extra limbs, floating objects, frames or lettering.")
GUIDE=(" Image 2 is an engraving technique example only. Use its balance of solid ink, white space, eye highlights, tapered curves and varied line weight. "
       "All subjects, individual features, clothing, age, pose and composition come exclusively from image 1. Return a single rendition of image 1.")

def guide(path):
    with Image.open(path or EXAMPLE) as src:
        im=ImageOps.exif_transpose(src).convert('RGBA')
        white=Image.new('RGBA',im.size,'white');white.alpha_composite(im)
    gray=white.convert('L')
    if min(gray.size)<96:raise ValueError("Use a larger stencil reference.")
    size=tuple(max(16,round(384*v/max(gray.size)/16)*16) for v in gray.size)
    mono=gray.point(lambda v:255 if v>=140 else 0)
    ink=mono.histogram()[0]/(mono.width*mono.height)
    if not .015<ink<.8:raise ValueError("Choose a dark ink stencil on white paper.")
    return mono.resize(size,Image.Resampling.LANCZOS).convert('RGB')

def frame(im,matte,boxes):
    w,h=im.size
    if matte is None:
        matte=im.convert('L').point(lambda v:255 if v<232 else 0)
    region=matte.point(lambda v:255 if v>=80 else 0).getbbox() or (0,0,w,h)
    boxes=[b for b in boxes if len(b)==4 and 0<=b[0]<b[2]<=w and 0<=b[1]<b[3]<=h]
    l,t,r,b=region
    if boxes:
        left=min(q[0] for q in boxes);right=max(q[2] for q in boxes)
        top=min(q[1] for q in boxes);bottom=max(q[3] for q in boxes)
        unit=max(max(q[2]-q[0],q[3]-q[1]) for q in boxes)
        # Leave room for hair and shoulders. Keep all detected faces in one crop.
        span=max((right-left)*1.88,unit*2.12,(bottom-top+unit*1.03)*1.08)
        cx=(left+right)/2+(.08*unit if len(boxes)>1 else 0)
        width=min(w,round(span));height=min(h,round(width*.94))
        height=max(height,min(h,round(bottom-top+unit*.78)))
        x=max(0,min(w-width,round(cx-width/2)))
        y=max(0,min(h-height,round(top-.40*unit)))
        if t<top and top-t<.85*unit:y=min(y,t)
        y=max(y,min(h-height,round(bottom+.14*unit-height)))
        box=(x,y,x+width,y+height)
        if any(q[0]<x or q[1]<y or q[2]>x+width or q[3]>y+height for q in boxes):box=(0,0,w,h)
    else:
        # A missed detection must not silently discard a person.
        box=region
    pad=max(2,round(max(box[2]-box[0],box[3]-box[1])*.018))
    framed=ImageOps.expand(im.crop(box),border=pad,fill='white')
    return framed,dict(status="applied",source_size=[w,h],crop_box=list(box),padding=pad,framed_size=list(framed.size),detected_faces=len(boxes),mode="portrait" if boxes else "subject bounds")

def detect(root,folder,cancel,*,portrait29=False):
    from ..likeness import find_runtime,local_mapper
    mapper=local_mapper(find_runtime(root),folder/"source.png",cancel,portrait29=portrait29)
    data=mapper(None,folder/"portrait-map")
    return [f['crop_box_xyxy'] for f in data['faces']]

def finish(im,threshold=128):
    # Upsample continuous tone before thresholding. Keep deep ink and high white
    # detail, use mild smoothing only around the boundary.
    if not 1<=threshold<=254:raise ValueError("Threshold outside 1–254")
    gray=im.convert('L')
    hi=gray.resize((gray.width*2,gray.height*2),Image.Resampling.BICUBIC)
    smooth=hi.filter(ImageFilter.GaussianBlur(.78))
    a=np.asarray(hi);s=np.asarray(smooth)
    tone=np.where((a<22)|(a>236),a,s)
    return Image.fromarray(np.where(tone<threshold,0,255).astype('uint8')).convert('RGB')

def ink_start(ref):
    """Bias the starting latent toward clean light areas and connected darks.
    The color reference remains untouched. No hair/eye shapes are pasted in.
    """
    lum=ref.convert('L')
    soft=lum.filter(ImageFilter.GaussianBlur(1.05))
    field=soft.filter(ImageFilter.GaussianBlur(max(6,min(ref.size)*.034)))
    pix=np.asarray(lum,dtype=np.float32)
    base=np.asarray(soft,dtype=np.float32)
    shade=np.asarray(field,dtype=np.float32)
    # Keep locally dark marks even in light faces, reduce broad gray modeling.
    tone=base+.70*(base-shade)+.40*(pix-base)
    ink=np.clip((tone-42)/94,0,1)
    ink=ink*ink*(3-2*ink)
    result=.75*255*ink+.25*pix
    return Image.fromarray(np.clip(result,0,255).astype(np.uint8)).convert('RGB')
