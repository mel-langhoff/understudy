"""Artist-reviewed, local feature fitting using the saved Makeup maps."""
import json,uuid
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFilter,ImageChops
from ..likeness import FEATURES,OVAL,load_points,pairs

def load(folder,image):
    folder=Path(folder)
    d=folder/'face-check/likeness/before'
    if not (d/'proposals.json').is_file():
        raise ValueError('No saved face maps. Choose a take generated with Makeup enabled.')
    data=json.loads((d/'proposals.json').read_text('utf8'))
    matches=pairs(data)
    if not matches:raise ValueError('Face pairing is incomplete. Use Refine / draw for this take.')
    a,sa,ma=load_points(d/'source',folder/'reference.png')
    b,sb,mb=load_points(d/'base',folder/'raw.png')
    if ma!=mb or sa!=sb or sb!=image.size or len(a)!=len(matches) or len(b)!=len(matches):
        raise ValueError('Landmark model, faces or canvas differ.')
    with Image.open(folder/'raw.png') as im:
        if ImageChops.difference(im.convert('RGB'),image.convert('RGB')).getbbox():
            raise ValueError('Maps belong to the original generation. Reopen the unchanged take before fitting.')
    return [(a[i]*sa,b[matches[i]]*sb) for i in sorted(matches)]

def align(a,b):
    # Fit stable head landmarks, excluding expression controls.
    ids=OVAL+[1,6,168]
    x=a[ids];y=b[ids]
    u=x-x.mean(0);v=y-y.mean(0)
    U,S,V=np.linalg.svd(u.T@v)
    R=U@V;scale=S.sum()/max(1,(u*u).sum())
    if np.linalg.det(R)<0 or R[0,0]<.92 or not .72<scale<1.38:
        raise ValueError('Unreliable head alignment.')
    return (a-x.mean(0))@R*scale+y.mean(0)

def polygon(size,points):
    out=Image.new('L',size)
    ImageDraw.Draw(out).polygon(list(map(tuple,points[OVAL])),fill=255)
    return out

def adjust(image,maps,index,features,amount):
    if not 0<amount<=1:raise ValueError('Invalid amount')
    a,b=maps[index];target=align(a,b);w,h=image.size
    span=float(np.ptp(b[OVAL,0]))
    if span<60 or span>1.1*w:raise ValueError('Face width outside usable range.')
    allowed=polygon(image.size,b)
    for k,other in enumerate(maps):
        if k==index:continue
        for face in other:
            allowed=ImageChops.subtract(allowed,polygon(image.size,face))
    # Feather inwards only. Exclude all other face polygons from sampling too.
    safe=allowed.filter(ImageFilter.MinFilter(5))
    soft=ImageChops.darker(safe,safe.filter(ImageFilter.GaussianBlur(max(1,span*.022))))
    x0,y0,x1,y1=allowed.getbbox() or (0,0,0,0)
    if x1-x0<10 or y1-y0<10:raise ValueError('No unshared face area.')
    y,x=np.mgrid[y0:y1,x0:x1]
    field=np.zeros((*x.shape,2));total=np.zeros(x.shape)
    logs={}
    for name in features:
        ids=FEATURES[name];p=b[ids];moves=target[ids]-p
        error=np.sqrt(np.mean(np.sum(moves**2,axis=1)))/span
        if error<.008 or error>.105:
            logs[name]='already close' if error<.008 else 'uncertain landmarks';continue
        # Mix shape change with translation. Limit the reach of any one point.
        moves=.72*moves+.28*np.median(moves,axis=0)
        norm=np.linalg.norm(moves,axis=1)
        moves*=np.minimum(1,.035*span/np.maximum(norm,.001))[:,None]*amount
        radius=span*(.081 if name=='lips' else .063)
        weight=np.zeros(x.shape);flow=np.zeros_like(field)
        count=0
        for src,delta in zip(p,moves):
            dst=src+delta
            if not all(0<=i<w and 0<=j<h and safe.getpixel((int(i),int(j))) for i,j in (src,dst)):continue
            r=((x-dst[0])**2+(y-dst[1])**2)/radius**2
            kernel=np.maximum(0,1-r/6)**3
            weight+=kernel;flow+=kernel[:,:,None]*delta;count+=1
        if count<max(3,int(np.ceil(len(ids)*.5))):
            logs[name]='overlaps protected edge';continue
        field+=flow;total+=weight;logs[name]=f'{count} controls'
    field/=np.maximum(1,total)[:,:,None]
    field*=np.asarray(soft.crop((x0,y0,x1,y1)))[:,:,None]/255
    # Keep the inverse map smooth and bounded even near a shared cheek.
    for _ in range(6):
        dy,dx=np.gradient(field,axis=(0,1))
        if np.max(np.sqrt((dx*dx+dy*dy).sum(2)))<.68:break
        field*=.74
    else:raise ValueError('Displacement too steep. Lower the amount.')
    sx=np.clip(x-field[:,:,0],0,w-1);sy=np.clip(y-field[:,:,1],0,h-1)
    i=sx.astype(int);j=sy.astype(int);u=(sx-i)[:,:,None];v=(sy-j)[:,:,None]
    I=np.minimum(i+1,w-1);J=np.minimum(j+1,h-1)
    valid=np.asarray(safe)[j,i]>0
    data=np.array(image.convert('RGB'),copy=True)
    patch=(1-v)*((1-u)*data[j,i]+u*data[j,I])+v*((1-u)*data[J,i]+u*data[J,I])
    data[y0:y1,x0:x1][valid]=np.rint(patch[valid]).astype('uint8')
    return Image.fromarray(data),logs,(x0,y0,x1,y1)

def save(folder,original,selected,metadata):
    if not ImageChops.difference(original,selected).getbbox():raise ValueError('No change to save.')
    dest=Path(folder)/'detail-revisions'/uuid.uuid4().hex[:12];dest.mkdir(parents=True)
    original.save(dest/'before.png');selected.save(dest/'selected.png')
    (dest/'fit.json').write_text(json.dumps(metadata,indent=2),'utf8')
    return dest

def start(ref,init,frame,folder,report):
    from .quality13 import underlay
    from .quality12 import feature_fields
    result=underlay(ref,init,frame,folder,report)
    if report['line_guidance']['status']!='applied':return result
    # Reduce heavy fold shadows below the faces. This is a location prior,
    # not clothing segmentation. Protect faces, white paper and deep ink.
    try:
        meta=json.loads((folder/'portrait-map/face_map.json').read_text('utf8'))
        skin,_=feature_fields(ref.size,meta,frame)
        ys=np.where(skin>.5)[0]
        if not len(ys):return result
        lower=np.clip((np.arange(ref.height)[:,None]-np.percentile(ys,75))/(.2*ref.height),0,1)
        tone=np.asarray(result.convert('L'),dtype=float)
        gate=lower*(1-skin)*np.clip((tone-18)/48,0,1)
        out=tone+.26*gate*(255-tone)
        report['line_guidance']['lower_shadow_lift']=True
        return Image.fromarray(np.rint(out).astype('uint8')).convert('RGB')
    except (KeyError,ValueError,TypeError,OSError,IndexError):
        return result

def polish(proof):
    """Smooth the binary proof at print resolution without redrawing features."""
    g=proof.convert('L')
    # Two different neighborhoods suppress edge chatter and hairline debris.
    median=g.filter(ImageFilter.MedianFilter(3))
    mid=median.filter(ImageFilter.GaussianBlur(1.35))
    wide=median.filter(ImageFilter.GaussianBlur(2.45))
    curve=Image.blend(mid,wide,.54)
    return curve.point(lambda v:255 if v>=128 else 0).convert('RGB')

def finish(im,threshold=128):
    from .quality13 import finish as cut
    return polish(cut(im,threshold))
