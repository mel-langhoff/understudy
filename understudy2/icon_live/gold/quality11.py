"""CPU preparation and guarded feature refinement for Icon Gold 11.0."""
from pathlib import Path
import json
import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageChops, ImageOps

def array(im):
    return np.asarray(im.convert('L'),dtype=np.float32)

def face_field(size,boxes,frame):
    w,h=size
    mask=Image.new('L',size)
    draw=ImageDraw.Draw(mask)
    if frame.get('status')=='applied':
        x,y,_,_=frame['crop_box'];pad=frame['padding'];W,H=frame['framed_size']
    else:
        x=y=pad=0; W,H=frame.get('source_size',size)
    for l,t,r,b in boxes:
        if r<=l or b<=t:continue
        draw.ellipse(((l-x+pad)*w/W,(t-y+pad)*h/H,(r-x+pad)*w/W,(b-y+pad)*h/H),fill=255)
    return mask.filter(ImageFilter.GaussianBlur(max(2,min(size)*.016)))

def prepare(ref,boxes,frame):
    """Retain local dark ridges in eyes and mouths while reducing uneven light."""
    gray=ref.convert('L')
    unit=min(ref.size)/640
    fine=array(gray.filter(ImageFilter.GaussianBlur(.7*unit)))
    middle=array(gray.filter(ImageFilter.GaussianBlur(3.2*unit)))
    field=array(gray.filter(ImageFilter.GaussianBlur(19*unit)))
    # Smooth transition between hard shadows and paper. Keep the unmodified
    # photograph on the reference branch of the workflow.
    tone=fine+.55*(fine-field)+.45*(fine-middle)
    ramp=np.clip((tone-36)/115,0,1)
    body=255*ramp*ramp*(3-2*ramp)
    contrast=(fine-field)/np.maximum(field,48)
    skin=np.clip(222+305*contrast+1.6*(fine-middle),0,255)
    skin=np.minimum(skin,80+fine*2.35)
    weight=array(face_field(ref.size,boxes,frame))/255
    gray_out=.83*((1-weight)*body+weight*skin)+.17*fine
    return Image.fromarray(np.clip(gray_out,0,255).astype('uint8')).convert('RGB')

def rescue(im):
    """Recover faint local ink and suppress smooth gray shading before proof."""
    g=im.convert('L');a=array(g)
    light=array(g.filter(ImageFilter.GaussianBlur(max(2.0,min(im.size)/95))))
    # Change ambiguous tones only. Uniform gray backgrounds trend toward white.
    confidence=np.clip(np.minimum(a-22,235-a)/48,0,1)
    lifted=np.clip(a+.73*(a-light)+np.clip((a-94)*.43,0,43)*np.clip(1+(a-light)/32,0,1),0,255)
    result=a+confidence*(lifted-a)
    return Image.fromarray(np.clip(result,0,255).astype('uint8')).convert('RGB')

def finish(im,threshold=128):
    from .ink_finish import render
    return render(rescue(im),threshold,'Balanced')

def feature_mask(size,points,others,groups,oval):
    """A soft interior mask restricted to the selected facial features."""
    def polygon(pts):
        mask=Image.new('L',size);ImageDraw.Draw(mask).polygon([tuple(p) for p in pts],fill=255);return mask
    interior=polygon(points[oval]).filter(ImageFilter.MinFilter(7))
    for other in others:
        interior=ImageChops.subtract(interior,polygon(other[oval]).filter(ImageFilter.MaxFilter(7)))
    zones=Image.new('L',size);draw=ImageDraw.Draw(zones)
    width=float(np.ptp(points[oval,0]))
    for ids in groups:
        xy=points[ids];lo=xy.min(0);hi=xy.max(0);pad=max(3,width*.045)
        draw.ellipse((*tuple(lo-pad),*tuple(hi+pad)),fill=255)
    return ImageChops.multiply(interior,zones.filter(ImageFilter.GaussianBlur(max(1,width*.012))))

def aligned(detail,source,target,anchors,size):
    """Map detail pixels into the original stencil using a similarity transform."""
    a=source[anchors];b=target[anchors]
    u=a-a.mean(0);v=b-b.mean(0)
    x,y=u.T
    M=np.stack((np.column_stack((x,-y)),np.column_stack((y,x))),axis=1).reshape(-1,2)
    params,_,rank,_=np.linalg.lstsq(M,v.ravel(),rcond=None)
    if rank!=2:raise ValueError('Degenerate face alignment.')
    c,s=params
    if not .35<np.hypot(c,s)<12 or abs(np.arctan2(s,c))>.28:raise ValueError('Large scale or angle change.')
    matrix=np.array([[c,-s],[s,c]])
    offset=b.mean(0)-matrix@a.mean(0)
    xy=(target-offset)@np.linalg.inv(matrix).T
    transform=tuple(np.column_stack((matrix,offset)).ravel())
    out=detail.transform(size,Image.Transform.AFFINE,transform,Image.Resampling.BICUBIC,fillcolor='white')
    return out,xy

def attempt(root,folder,selected,report,faces,settings,emit,cancel):
    """At most one additional GPU job. Any uncertainty keeps the chosen take."""
    from . import detail10 as detail
    from .. import likeness as lk
    from .engine import read_photo
    before=faces.get('before_proposals',{})
    current=faces.get('after_proposals',{}) if faces.get('status') in ('accepted','partial_review') else before
    match=lk.pairs(current)
    if not match:return selected,dict(status='skipped',reason='Complete photo and stencil pairing unavailable.')
    base=read_photo(selected);folder=Path(folder)
    stage=folder/'face-check/likeness'/('before' if current is before else 'after')
    source,sz,_=lk.load_points(stage/'source',folder/'face-check/source.png')
    targets,bs,_=lk.load_points(stage/'base',selected)
    if bs!=base.size or sz!=bs:raise ValueError('Mismatched face maps.')
    src=[p*np.array(bs) for p in source];dst=[p*np.array(bs) for p in targets]
    keys=('left_eye','right_eye','lips')
    def errors(a,b):return lk.stats(a,b)['features']
    def priority(i):return max(errors(src[i],dst[match[i]])[k] for k in keys)
    i=max(match,key=priority);j=match[i]
    old=errors(src[i],dst[j])
    if priority(i)<.026:return selected,dict(status='skipped',reason='No large eye or lip displacement detected.')
    pts=src[i][lk.OVAL];lo=pts.min(0);hi=pts.max(0)
    if min(hi-lo)<64:raise ValueError('Face too small for a guarded refinement.')
    box=detail.crop_box((*lo,*hi),bs)
    photo=read_photo(folder/'source.png')
    frame=report.get('framing',{})
    if frame.get('status')=='applied':
        photo=ImageOps.expand(photo.crop(tuple(frame['crop_box'])),border=frame['padding'],fill='white')
    if photo.size!=read_photo(folder/'prepared.png').size:raise ValueError('Photo crop mismatch.')
    emit('Refining face '+str(i+1)+' · one extra 512 px render',0,0)
    crop=detail.sample(photo,box,bs)
    patch,job=detail.redraw(root,folder,crop,settings.seed,settings.strength,settings.cfg,settings.visual_style and not settings.subject18,emit,cancel,all_six=settings.all_six)
    if cancel():raise InterruptedError('Cancelled')
    runtime=lk.find_runtime(root)
    mapping=lk.local_mapper(runtime,job/'reference.png',cancel)
    check=mapping(job/'raw.png',job/'geometry')
    if lk.pairs(check)!={0:0}:raise ValueError('Detail crop did not contain one unambiguous face.')
    landmarks,ps,_=lk.load_points(job/'geometry/base',job/'raw.png')
    anchors=[33,133,263,362,1,10,152,234,454]
    mapped,proposal=aligned(patch,src[i],landmarks[0]*np.array(ps),anchors,bs)
    improved=errors(src[i],proposal)
    keep=[k for k in keys if old[k]>.022 and improved[k]+.006<old[k] and improved[k]<.055]
    from .expression202 import mouth,conflict
    if 'lips' in keep and conflict({'state':'closed'} if settings.mouth_mode=='closed' else mouth(src[i]),mouth(proposal)):
        keep.remove('lips')
    if not keep:raise ValueError('No feature improved enough to replace it.')
    mask=feature_mask(bs,src[i],[p for n,p in enumerate(src) if n!=i]+[p for n,p in enumerate(dst) if n!=j],
                      [lk.FEATURES[k] for k in keep],lk.OVAL)
    if not mask.getbbox():raise ValueError('No safe feature area.')
    out=Image.composite(mapped,base,mask)
    if not ImageChops.difference(out,base).getbbox():raise ValueError('No pixels changed.')
    path=folder/'feature-pass.png';out.save(path);mask.save(folder/'feature-mask.png')
    review=folder/'feature-review'
    final=lk.local_mapper(runtime,folder/'face-check/source.png',cancel)(path,review)
    if lk.pairs(final)!=match:raise ValueError('Pairing changed on final review.')
    actual,shape,_=lk.load_points(review/'base',path)
    if shape!=bs:raise ValueError('Recheck size mismatch.')
    prior={k:lk.stats(src[k],dst[v]) for k,v in match.items()}
    post={k:lk.stats(src[k],actual[v]*np.array(bs)) for k,v in match.items()}
    if not lk.accept(prior,post,{i}) or any(post[i]['features'][k]>=old[k] for k in keep):
        raise ValueError('Final landmark check did not confirm improvement.')
    return path,dict(status='accepted',face=i+1,features=keep,before=prior[i],after=post[i],job=str(job))
