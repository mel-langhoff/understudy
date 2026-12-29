"""Icon Gold 13.0. Geometry from the source supplies a soft drawing underlay."""
import json
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
from .quality12 import bridge,OVAL
from .ink_finish import despeckle

# Ordered eyelid and inner smile contours in the installed 478 landmark schema.
LIDS=((33,246,161,160,159,158,157,173,133),
      (263,466,388,387,386,385,384,398,362))
LOWER=((33,7,163,144,145,153,154,155,133),
       (263,249,390,373,374,380,381,382,362))
LIP=(78,191,80,81,82,13,312,311,310,415,308)
BASE=(78,95,88,178,87,14,317,402,318,324,308)

def stroke(draw,coords,weight):
    # Quadratic corner cutting and a tapered ribbon, drawn at high resolution.
    p=np.asarray(coords,float)
    for _ in range(2):
        left=.75*p[:-1]+.25*p[1:];right=.25*p[:-1]+.75*p[1:]
        p=np.vstack((p[0],np.stack((left,right),axis=1).reshape(-1,2),p[-1]))
    delta=np.gradient(p,axis=0)
    n=np.column_stack((-delta[:,1],delta[:,0]))/np.maximum(np.linalg.norm(delta,axis=1)[:,None],.001)
    offset=n*(weight*.5*np.sin(np.linspace(0,np.pi,len(p)))**.58)[:,None]
    draw.polygon([tuple(pt) for pt in np.vstack([p+offset,(p-offset)[::-1]])],fill=255)

def mark_map(meta,frame,size):
    W,H=meta['image_size_wh'];x=y=pad=0
    if frame.get('status')=='applied':
        if frame['source_size']!=[W,H]:raise ValueError('Different photo dimensions')
        x,y,_,_=frame['crop_box'];pad=frame['padding'];W,H=frame['framed_size']
    w,h=size
    mask=Image.new('L',(w*3,h*3));pen=ImageDraw.Draw(mask);count=0
    for face in meta['faces']:
        rows=face['landmarks']
        if len(rows)!=478 or any(pt['index']!=i for i,pt in enumerate(rows)):continue
        pts=np.array([((p['pixel_x']-x+pad)*w/W,(p['pixel_y']-y+pad)*h/H) for p in rows])
        if not np.isfinite(pts).all():continue
        width=np.ptp(pts[OVAL,0])
        if width<68 or width>w*1.1:continue
        paths=[]
        for upper,lower in zip(LIDS,LOWER):
            U=pts[list(upper)];D=pts[list(lower)]
            span=np.linalg.norm(U[0]-U[-1])
            if not .085*width<span<.37*width:continue
            paths.append((U,.014))
            if np.linalg.norm(U[4]-D[4])>.033*width:paths.append((D[2:-2],.006))
        top=pts[list(LIP)];bottom=pts[list(BASE)]
        if .16*width<np.linalg.norm(top[0]-top[-1])<.73*width:
            paths.append((top,.012))
            if np.linalg.norm(top[5]-bottom[5])>.035*width:paths.append((bottom,.010))
        for path,factor in paths:
            if np.any(path<0) or np.any(path>=[w,h]):continue
            stroke(pen,path*3,max(2,3*factor*width));count+=1
    return mask.resize(size,Image.Resampling.LANCZOS),count

def masses(ref,init,meta,frame):
    """Group low-frequency shadow masses. Lift bright strands against dark locks."""
    from .quality12 import feature_fields
    face,_=feature_fields(ref.size,meta,frame)
    gray=ref.convert('L')
    u=min(ref.size)/640
    def blur(radius):
        return np.asarray(gray.filter(ImageFilter.GaussianBlur(radius*u)),dtype=np.float32)
    near,mid,broad=blur(1.3),blur(4.8),blur(16)
    shadow=np.clip((mid-56)/54,0,1)
    paper=shadow**2*(3-2*shadow)
    # Use sustained bright ridges, suppress isolated fine texture.
    ribbon=np.clip(((near-mid)*.65+(near-broad)*.35-6)/17,0,1)
    light=np.maximum(paper,ribbon*np.clip((110-mid)/44,0,1))
    cut=10+236*light
    protected=np.asarray(Image.fromarray((face*255).astype('uint8')).filter(
        ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(max(2,u*6))),dtype=np.float32)/255
    tone=np.asarray(init.convert('L'),dtype=np.float32)
    mix=.54*(1-protected)*np.clip((245-mid)/48,0,1)
    return tone+(cut-tone)*mix

def underlay(ref,init,frame,folder,report):
    # The photo itself remains the unmodified first reference. No predicted
    # teeth, pupils or generic face template is overlaid on the final artwork.
    info=report['line_guidance']={'status':'fallback'}
    try:
        meta=json.loads((folder/'portrait-map/face_map.json').read_text('utf8'))
        W,H=meta['image_size_wh']
        if frame.get('source_size',[W,H])!=[W,H]:raise ValueError('Source size mismatch')
        for face in meta['faces']:
            for pt in face['landmarks']:
                if 'pixel_x' not in pt or 'pixel_y' not in pt:
                    pt['pixel_x']=float(pt['x'])*W
                    pt['pixel_y']=float(pt['y'])*H
        mask,n=mark_map(meta,frame,ref.size)
        if not n:raise ValueError('No reliable feature contours')
        lum=np.asarray(ref.convert('L'),dtype=np.float32)
        local=np.asarray(ref.convert('L').filter(ImageFilter.GaussianBlur(3.0)),dtype=np.float32)
        # Keep bright glints and tooth surfaces. Give more weight to strokes
        # that also have dark photographic evidence.
        weight=np.asarray(mask,dtype=np.float32)/255*np.clip(.46+(local-lum)/100,.10,.84)
        tone=masses(ref,init,meta,frame)
        weight*=np.clip((245-lum)/48,0,1)
        out=tone*(1-weight)+np.minimum(tone,16)*weight
        mask.save(folder/'source-strokes.png')
        info.update(status='applied',curves=n,shadow_grouping=True)
        return Image.fromarray(np.rint(out).astype('uint8')).convert('RGB')
    except (OSError,ValueError,TypeError,IndexError,KeyError,ZeroDivisionError) as exc:
        info['reason']=str(exc);return init

def smooth(field):
    # Smooth predominantly parallel to strong local contours. Restrict
    # diffusion across them, especially where two opposing edges are close.
    original=field.copy()
    for step in range(4):
        p=np.pad(field,1,mode='edge')
        mid=p[1:-1,1:-1]
        gx=(p[1:-1,2:]-p[1:-1,:-2])*.5
        gy=(p[2:,1:-1]-p[:-2,1:-1])*.5
        xx=p[1:-1,2:]+p[1:-1,:-2]-2*mid
        yy=p[2:,1:-1]+p[:-2,1:-1]-2*mid
        xy=(p[2:,2:]+p[:-2,:-2]-p[2:,:-2]-p[:-2,2:])*.25
        change=(gx*gx*yy+gy*gy*xx-2*gx*gy*xy)/(gx*gx+gy*gy+144)
        field=np.clip(mid+.175*change,original-74,original+74)
    return field

def finish(im,threshold=128):
    if not 1<=threshold<=254:raise ValueError('Threshold out of range')
    if im.width*im.height*9>20000000:raise ValueError('Image too large for Cut ink')
    gray=im.convert('L')
    a=np.asarray(gray,dtype=np.float32)
    shade=np.asarray(gray.filter(ImageFilter.GaussianBlur(max(3,min(im.size)*.013))),dtype=np.float32)
    # Separately handle dark lines on lit paper and white slivers in a shadow.
    local=a-shade
    confidence=np.clip(np.minimum(a-18,238-a)/52,0,1)
    correction=np.clip(local*.94+np.clip((a-80)*.58,0,54)*np.clip(1+local/28,0,1),-64,58)
    tone=a+confidence*correction
    raw=tone<threshold
    linked=bridge(raw)
    cleaned=despeckle(linked)
    # Keep emphatic fine marks close to larger lines in the drawing.
    nearby=np.asarray(Image.fromarray(cleaned.astype('uint8')).filter(ImageFilter.MaxFilter(7)))>0
    p=np.pad(raw,1);h,w=raw.shape
    adjacent=sum(p[i:i+h,j:j+w].astype("uint8") for i in range(3) for j in range(3))>1
    kept=cleaned|(raw & nearby & adjacent & (a<38))
    tone[raw&~kept]=255;tone[kept&~raw]=0
    field=smooth(tone)
    # A wider kernel smooths broad contours while narrow cuts retain the local field.
    src=Image.fromarray(np.clip(tone,0,255).astype("uint8"))
    dark=src.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(5))
    light=src.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(5))
    broad=(np.asarray(dark)<threshold) & (np.asarray(light)>=threshold)
    soft=np.asarray(src.filter(ImageFilter.GaussianBlur(1.05)))
    field=np.where(broad,.26*field+.74*soft,field)
    # Pin high-confidence line cores and tiny white holes. Avoid one-pixel
    # islands from unconditionally stamping marks after enlargement.
    field=np.where(kept & (tone<threshold-35),np.minimum(field,threshold-33),field)
    field=np.where(~kept & (tone>threshold+35),np.maximum(field,threshold+33),field)
    edge=Image.fromarray(np.clip(field,0,255).astype('uint8'))
    hi=edge.resize((3*im.width,3*im.height),Image.Resampling.BICUBIC)
    return hi.filter(ImageFilter.GaussianBlur(.84)).point(lambda v:0 if v<threshold else 255).convert('RGB')
