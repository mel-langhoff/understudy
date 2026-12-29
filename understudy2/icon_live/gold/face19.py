"""Local high-resolution portrait detail. Geometry is a proposal, never identity verification."""
import json
import uuid
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import engine
from . import detail10 as detail

SIZE=512
ANCHORS=(10,152,234,454,168,6,197,195)
PROMPT=("Render the exact selected person's face as a faithful two-ink engraving. Preserve the original "
        "head angle, eye opening, iris direction, eyelid folds, eyebrow position, nose width, mouth corners, "
        "lip contact or opening and asymmetry. Preserve age and natural expression. Closed lips must stay closed; depict teeth only if visible in the photo. "
        "Use smooth black tapered accents on white skin, tiny white eye highlights only where appropriate, "
        "and clean white separations between fine features. No exaggerated smile, swollen lips, makeup, "
        "added teeth, photographic gray, stipple, hatching, or decoration. Keep the crop framing.")

def box_for(rect,size):
    w,h=size
    l,t,r,b=map(int,rect)
    if not (0<=l<r<=w and 0<=t<b<=h and min(r-l,b-t)>=12):
        raise ValueError("Draw around the whole face, including the chin and forehead (at least 12 pixels across).")
    d=min(w,h,max(24,round(max(r-l,b-t)*1.4)))
    if d<max(r-l,b-t):raise ValueError("Choose one face at a time.")
    x=min(w-d,max(0,(l+r-d)//2));y=min(h-d,max(0,(t+b-d)//2))
    return x,y,x+d,y+d

def saved_faces(folder,record,size):
    """Use all available source detections, including unmatched ones. UI also supports manual boxes."""
    from ..likeness import OVAL
    folder=Path(folder);w,h=size
    candidates=[]
    for path,original in [(folder/'face-check/likeness/before/source/face_map.json',False),
                          (folder/'portrait-map/face_map.json',True)]:
        try:
            m=json.loads(path.read_text('utf8'))
            W,H=m['image_size_wh'];x=y=pad=0
            if original and record.get('framing',{}).get('status')=='applied':
                f=record['framing']
                if list((W,H))!=f['source_size']:continue
                x,y,_,_=f['crop_box'];pad=f['padding'];Wf,Hf=f['framed_size']
            else:Wf,Hf=W,H
            for face in m['faces']:
                p=np.array([[v['x']*W,v['y']*H] for v in face['landmarks']],float)
                if p.shape!=(478,2) or not np.isfinite(p).all():continue
                p=(p[OVAL]-[x-pad,y-pad])*[w/Wf,h/Hf]
                lo=np.floor(p.min(0)).astype(int);hi=np.ceil(p.max(0)).astype(int)
                l,t,r,b=map(int,(*lo,*hi))
                # Exclude faces that were cropped out, keep distinct detections.
                if not 0<=l<r<=w or not 0<=t<b<=h or min(r-l,b-t)<12:continue
                area=(r-l)*(b-t)
                def same(q):
                    inter=max(0,min(r,q[2])-max(l,q[0]))*max(0,min(b,q[3])-max(t,q[1]))
                    return inter/max(1,area+(q[2]-q[0])*(q[3]-q[1])-inter)>.35
                if not any(same(q) for q in candidates):candidates.append((l,t,r,b))
        except (KeyError,ValueError,TypeError,OSError,IndexError,ZeroDivisionError):continue
    return sorted(candidates,key=lambda b:((b[1]+b[3])//2,(b[0]+b[2])//2))

def similarity(a,b):
    """Least-squares orientation-preserving similarity, source -> destination."""
    a=np.asarray(a,float);b=np.asarray(b,float)
    u=a-a.mean(0);v=b-b.mean(0)
    X,Y=u.T
    M=np.stack((np.column_stack((X,-Y)),np.column_stack((Y,X))),axis=1).reshape(-1,2)
    params,_,rank,_=np.linalg.lstsq(M,v.ravel(),rcond=None)
    c,s=params
    if rank!=2 or not .58<np.hypot(c,s)<1.72 or abs(np.arctan2(s,c))>.48:
        raise ValueError("Face placement differs too much for automatic alignment.")
    matrix=np.array([[c,-s],[s,c]])
    offset=b.mean(0)-matrix@a.mean(0)
    return matrix,offset

def transform(points,matrix,offset):
    return np.asarray(points)@matrix.T+offset

def align_image(image,matrix,offset):
    inv=np.linalg.inv(matrix)
    affine=tuple(np.column_stack((inv,-inv@offset)).ravel())
    return image.transform(image.size,Image.Transform.AFFINE,affine,Image.Resampling.BICUBIC,fillcolor='white')

def proposal(picture,source,current,new,mouth_mode="auto"):
    """Align stable geometry and propose only improved eyes, brows, nose and mouth."""
    from ..likeness import OVAL, FEATURES, stats
    for p in (source,current,new):
        if p.shape!=(478,2) or not np.isfinite(p).all():raise ValueError("Missing face landmarks.")
        if np.ptp(p[OVAL,0])<55:raise ValueError("Select a tighter face crop.")
    m,o=similarity(source[list(ANCHORS)],current[list(ANCHORS)])
    target=transform(source,m,o)
    m2,o2=similarity(new[list(ANCHORS)],current[list(ANCHORS)])
    candidate=transform(new,m2,o2)
    width=np.ptp(current[OVAL,0])
    if any(np.linalg.norm(np.mean(p[OVAL],axis=0)-np.mean(current[OVAL],axis=0))>.22*width for p in (target,candidate)):
        raise ValueError("Face centers disagree.")
    def interior(points):
        mask=Image.new('L',picture.size)
        ImageDraw.Draw(mask).polygon(list(map(tuple,points[OVAL])),fill=255)
        return mask.filter(ImageFilter.MinFilter(9))
    safe=ImageChops.darker(interior(current),ImageChops.darker(interior(target),interior(candidate)))
    old=stats(target,current)['features'];fresh=stats(target,candidate)['features']
    masks={};scores={}
    for key,indices in FEATURES.items():
        p=np.vstack((target[indices],current[indices],candidate[indices]))
        lo=p.min(0)-max(5,width*.047);hi=p.max(0)+max(5,width*.047)
        zone=Image.new('L',picture.size)
        ImageDraw.Draw(zone).ellipse((*lo,*hi),fill=255)
        mask=ImageChops.multiply(safe,zone)
        if mask.getbbox():masks[key]=mask
        scores[key]={'before':round(old[key],5),'candidate':round(fresh[key],5),
                     'suggested':bool(key in masks and fresh[key]+.004<old[key] and fresh[key]<.085)}
    from .expression202 import mouth,conflict
    if 'lips' in scores and conflict({'state':'closed'} if mouth_mode=='closed' else mouth(source),mouth(new)):
        scores['lips'].update(suggested=False,state_conflict=True)
    return align_image(picture,m2,o2),masks,scores

def assisted(root,job,photo,current,candidate,emit,cancel,mouth_mode="auto"):
    from .. import likeness as lk
    # Paired mapping at 512px helps tiny faces. Each crop must contain one
    # unambiguous face; artist can use manual paint if detector is uncertain.
    job=Path(job);stage=job/'face19-review';stage.mkdir()
    source=stage/'photo.png';base=stage/'existing.png';new=stage/'redrawn.png'
    photo.resize((SIZE,SIZE),Image.Resampling.LANCZOS).save(source)
    current.resize((SIZE,SIZE),Image.Resampling.BICUBIC).save(base);candidate.save(new)
    mapper=lk.local_mapper(lk.find_runtime(root),source,cancel)
    pts=[];digest=None
    for name,path in [('existing',base),('candidate',new)]:
        if cancel():raise InterruptedError("Cancelled")
        emit('Makeup · mapping '+name+' face crop',0,0)
        d=stage/name;info=mapper(path,d)
        if lk.pairs(info)!={0:0}:raise ValueError("Select a crop containing one clearly visible face.")
        a,sa,ha=lk.load_points(d/'source',source);b,sb,hb=lk.load_points(d/'base',path)
        if ha!=hb or (digest is not None and digest!=ha):raise ValueError("Landmark models differ.")
        digest=ha;pts.append((a[0]*np.array(sa),b[0]*np.array(sb)))
    if not np.allclose(pts[0][0],pts[1][0],atol=1.0):raise ValueError("Source mapping changed.")
    result,masks,scores=proposal(candidate,pts[0][0],pts[0][1],pts[1][1],mouth_mode)
    result.save(stage/'aligned.png')
    (stage/'geometry.json').write_text(json.dumps(scores,indent=2),'utf8')
    return result,masks,scores

def redraw(root,folder,photo,current,seed,emit,cancel,generator=None,reviewer=None,mouth_mode="auto"):
    # Deliberately only one source face. Original shot from disk, no other people's style examples.
    s=engine.Settings(edge=SIZE,seed=seed,steps=20,cfg=1.5,strength=1.0,denoise=.82,
        remove_background=False,auto_frame=False,visual_style=False,portrait=True,
        subject18='Portraits',art17='Fine detail',prompt_text=PROMPT,mouth_mode=mouth_mode)
    if cancel():raise InterruptedError('Cancelled')
    from .progress16 import Meter
    meter=Meter(emit)
    meter.send('Preparing face crop',1)
    job=Path((generator or engine.generate)(root,photo,s,meter.main,cancel=cancel,
                detail_parent=Path(folder)/'detail-jobs'))
    if cancel():raise InterruptedError('Cancelled')
    if json.loads((job/'report.json').read_text('utf8')).get('status')!='review':
        raise ValueError('Face drawing failed; previous artwork unchanged.')
    candidate=detail.rgb(job/'raw.png')
    if candidate.size!=(SIZE,SIZE):raise ValueError('Unexpected face drawing dimensions.')
    try:
        meter.send('Drawing ready · checking geometry',89)
        def mapping_progress(msg,*_):
            meter.send(str(msg),95 if 'candidate' in str(msg) else 91)
        aligned,masks,scores=reviewer(root,job,photo,current,candidate,mapping_progress,cancel) if reviewer else assisted(root,job,photo,current,candidate,mapping_progress,cancel,mouth_mode)
        note='Landmark proposal ready. Compare against the photograph before keeping any features.'
        if scores.get('lips',{}).get('state_conflict'):
            note+=' Mouth opening differs from requested treatment; lips excluded from suggested mask.' 
    except InterruptedError:raise
    except Exception as exc:
        if cancel():raise InterruptedError('Cancelled')
        aligned=candidate;masks={};scores={};note='Automatic alignment unavailable: '+str(exc)
    if cancel():raise InterruptedError('Cancelled')
    meter.send('Loading face preview',99)
    return aligned,job,masks,scores,note

def soften(mask):
    return ImageChops.multiply(mask,mask.filter(ImageFilter.GaussianBlur(2)))

def revision(folder,base,box,patch,mask,job,scores):
    """Save the 512px crop separately and the same-size compatibility preview."""
    if patch.size!=(SIZE,SIZE) or mask.size!=patch.size or mask.mode!='L' or not mask.getbbox():
        raise ValueError("Paint or select the facial details to keep.")
    original=base.crop(box);soft=soften(mask)
    # Downsample the selected detail for the legacy raw preview. The layered
    # print proof retains the 512px source crop and independent mask.
    low_mask=soft.resize(original.size,Image.Resampling.LANCZOS)
    low=Image.composite(patch.resize(original.size,Image.Resampling.LANCZOS),original,low_mask)
    result=base.copy();result.paste(low,box)
    if not ImageChops.difference(result,base).getbbox():
        raise ValueError("No visible change to the face crop.")
    dest=Path(folder)/'detail-revisions'/uuid.uuid4().hex[:12];dest.mkdir(parents=True)
    for name,im in [('before',base),('selected',result),('face-detail',patch),
                    ('face-mask',soft),('face-low',low)]:im.save(dest/(name+'.png'))
    meta={'version':'19.0','box':list(box),'raw_size':list(base.size),'job':str(job),'geometry':scores}
    (dest/'face19.json').write_text(json.dumps(meta,indent=2),'utf8')
    return result,dest

def print_layers(proof,raw,record,threshold):
    """Restore saved high-resolution facial ink only over a still-matching raw region."""
    folder=Path(record['folder']).resolve()
    out=proof.convert('RGB').copy();w,h=raw.size;W,H=out.size
    for entry in record.get('face19_layers',[]):
        try:
            d=Path(entry).resolve()
            if not d.is_relative_to(folder/'detail-revisions'):continue
            meta=json.loads((d/'face19.json').read_text('utf8'))
            l,t,r,b=map(int,meta['box'])
            if meta['raw_size']!=list(raw.size) or not (0<=l<r<=w and 0<=t<b<=h):continue
            low=detail.rgb(d/'face-low.png')
            if low.size!=(r-l,b-t) or ImageChops.difference(raw.convert('RGB').crop((l,t,r,b)),low).getbbox():continue
            box=(round(l*W/w),round(t*H/h),round(r*W/w),round(b*H/h))
            size=(box[2]-box[0],box[3]-box[1])
            if min(size)<1:continue
            patch=detail.rgb(d/'face-detail.png').convert('L')
            with Image.open(d/'face-mask.png') as im:mask=im.convert('L')
            if patch.size!=(SIZE,SIZE) or mask.size!=patch.size:continue
            tone=patch.resize(size,Image.Resampling.LANCZOS)
            prepared=tone.point(lambda x:255 if x>=threshold else 0).convert('RGB')
            alpha=mask.resize(size,Image.Resampling.LANCZOS)
            old=out.crop(box);mixed=Image.composite(prepared,old,alpha)
            out.paste(mixed.convert('L').point(lambda x:255 if x>=128 else 0).convert('RGB'),box)
        except (OSError,ValueError,KeyError,TypeError):continue
    return out
