"""One-pass portrait conditioning and stroke-aware binary ink."""
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from .quality11 import prepare as previous, array
from .ink_finish import despeckle

# MediaPipe feature contours in winding order
OVAL=[10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109]
FEATURES=[[33,160,158,133,153,144],[362,385,387,263,373,380],
          [61,40,37,0,267,270,291,321,314,17,84,91],
          [70,63,105,66,107],[336,296,334,293,300],[98,97,2,326,327,1]]

def feature_fields(size,meta,frame):
    w,h=size
    W,H=meta['image_size_wh'];x=y=pad=0
    if frame.get('status')=='applied':
        if [W,H]!=frame['source_size']:raise ValueError('Landmark source size mismatch')
        x,y,_,_=frame['crop_box'];pad=frame['padding'];W,H=frame['framed_size']
    skin=Image.new('L',size);features=Image.new('L',size)
    for face in meta['faces']:
        rows=face['landmarks']
        if len(rows)!=478:raise ValueError('Landmark count')
        pts=np.asarray([((p['pixel_x']-x+pad)*w/W,(p['pixel_y']-y+pad)*h/H) for p in rows])
        if not np.isfinite(pts).all():raise ValueError('Invalid landmark location')
        width=np.ptp(pts[OVAL,0])
        if width<36:continue
        ImageDraw.Draw(skin).polygon(list(map(tuple,pts[OVAL])),fill=255)
        pen=ImageDraw.Draw(features)
        for indices in FEATURES:
            path=list(map(tuple,pts[indices]))
            pen.polygon(path,fill=255)
            pen.line(path+[path[0]],fill=255,width=max(3,round(width*.061)),joint='curve')
    blur=max(1,min(size)*.0055)
    return [array(m.filter(ImageFilter.GaussianBlur(blur)))/255 for m in (skin,features)]

def prepare(ref,boxes,frame,folder,report):
    # Preserve exact color on reference input 0. Only modify the VAE starting image.
    result=previous(ref,boxes,frame)
    try:
        meta=json.loads((folder/'portrait-map/face_map.json').read_text('utf8'))
        skin,focus=feature_fields(ref.size,meta,frame)
        if not np.any(focus):raise ValueError('No mapped eye or mouth regions')
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        report['portrait_detail']={'status':'fallback','reason':str(exc)}
        return result
    gray=ref.convert('L')
    u=max(.5,min(ref.size)/640)
    broad=array(gray.filter(ImageFilter.GaussianBlur(10*u)))
    fine=array(gray.filter(ImageFilter.GaussianBlur(.62*u)))
    medium=array(gray.filter(ImageFilter.GaussianBlur(2.7*u)))
    # Normalize illumination locally. Retain photographic ridges in mapped areas.
    ridge=np.clip((medium-fine)*1.4+(broad-fine)*.56,-64,96)
    detail=np.clip(189-2.65*ridge+.26*(fine-125),0,255)
    start=array(result)
    paper=start+.40*(255-start)*np.clip((start-32)/112,0,1)
    face=(1-focus)*paper+focus*(.28*start+.72*detail)
    final=start+(face-start)*skin
    Image.fromarray((focus*255).astype('uint8')).save(folder/'feature-focus.png')
    report['portrait_detail']={'status':'applied','faces':len(meta['faces'])}
    return Image.fromarray(np.clip(final,0,255).astype('uint8')).convert('RGB')

def bridge(ink):
    # Require two collinear runs at least two pixels long, with no side walls.
    h,w=ink.shape
    pad=np.pad(ink,2)
    def at(x,y):return pad[y+2:y+2+h,x+2:x+2+w]
    candidates=np.zeros_like(ink)
    for x,y in ((1,0),(0,1),(1,1),(1,-1)):
        line=at(x,y)&at(-x,-y)&at(2*x,2*y)&at(-2*x,-2*y)
        sides=at(-y,x)|at(y,-x)
        candidates|=line & ~sides
    # Protect small white holes, where more than two neighbors are ink.
    near=sum(at(x,y).astype('uint8') for x in (-1,0,1) for y in (-1,0,1))
    return ink | (candidates & (near==2))

def finish(im,threshold=128):
    if not 1<=threshold<=254:raise ValueError('Invalid threshold')
    src=im.convert('L');a=array(src)
    local=array(src.filter(ImageFilter.GaussianBlur(max(2,min(src.size)/85))))
    # Suppress wide gray washes, recover dark local marks. Never flip solid cores.
    tone=a+np.clip(np.minimum(a-25,231-a)/45,0,1)*np.clip((a-local)*.83+np.clip((a-88)*.42,0,48)*np.clip(1+(a-local)/25,0,1),-53,47)
    raw=tone<threshold
    keep=despeckle(bridge(raw))
    tone[raw & ~keep]=255;tone[keep & ~raw]=0
    # Regularize contours at two scales. Preserve thin ridges and interior holes.
    base=Image.fromarray(np.clip(tone,0,255).astype('uint8'))
    black=base.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(5))
    white=base.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(5))
    broad=(array(black)<64)&(array(white)>191)
    smooth=array(base.filter(ImageFilter.GaussianBlur(1.2)))
    near=array(base.filter(ImageFilter.GaussianBlur(.58)))
    values=np.where(broad,.91*smooth+.09*tone,.45*near+.55*tone)
    # Lift local contrast in delicate strokes while keeping open channels.
    values=np.where(~broad & keep,np.minimum(values,threshold-18),values)
    values=np.where(~broad & ~keep,np.maximum(values,threshold+18),values)
    out=Image.fromarray(np.clip(values,0,255).astype('uint8'))
    out=out.resize((3*im.width,3*im.height),Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(.56))
    return out.point(lambda v:0 if v<threshold else 255).convert('RGB')

def structure(photo,folder,frame,ref,report):
    """Use true source feature crops, retaining catchlights and fine dark contours."""
    from PIL import ImageOps
    path=folder/'portrait-map/face_map.json'
    if not path.is_file():return ref
    try:
        meta=json.loads(path.read_text('utf8'))
        if meta['image_size_wh']!=list(photo.size):return ref
        skin,focus=feature_fields(ref.size,meta,frame)
        if not np.any(focus):return ref
        src=photo.convert('RGB')
        if frame.get('status')=='applied':
            src=ImageOps.expand(src.crop(tuple(frame['crop_box'])),border=frame['padding'],fill='white')
        # Enhance source lines before downsampling. Reintroduce photo details only
        # inside the feature mask, never the background or adjacent clothing.
        src=src.resize(ref.size,Image.Resampling.LANCZOS)
        original=np.asarray(src,dtype=np.float32)
        gray=array(src);low=array(src.filter(ImageFilter.GaussianBlur(2.1)))
        delta=np.clip(.78*(gray-low),-38,38)
        enhanced=np.clip(original+delta[:,:,None],0,255)
        weight=(skin*focus*.84)[:,:,None]
        current=np.asarray(ref,dtype=np.float32)
        report['color_detail']='photo contrast within detected features'
        return Image.fromarray(np.rint(current+weight*(enhanced-current)).astype('uint8'))
    except (ValueError,TypeError,KeyError,IndexError,OSError) as e:
        report['color_detail']='skipped '+str(e)
        return ref
