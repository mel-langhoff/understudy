"""Full-frame consensus fusion. SAM is local guidance, never a crop."""
import numpy as np
from PIL import Image, ImageFilter

def combine(photo,maps,weights,out):
    size=photo.size
    def gray(im):return np.asarray(im.convert('L').resize(size,Image.Resampling.LANCZOS),dtype=np.float32)/255
    def w(k):return max(0,min(1.5,weights.get(k,100)/100))
    src=gray(photo.filter(ImageFilter.GaussianBlur(max(1,min(size)/180))))
    field=np.ones_like(src)
    if 'birefnet' in maps and w('birefnet'):
        m=gray(maps['birefnet']); field=1-np.minimum(1,w('birefnet'))*(1-m)
        if (field>.35).mean()<.08:field=np.ones_like(src)
    valid=field>.35
    local=gray(maps['sam'])*w('sam') if 'sam' in maps else np.zeros_like(src)
    face=gray(maps['bisenet'])*w('bisenet') if 'bisenet' in maps else np.zeros_like(src)
    structural=[]; artistic=[]
    for k,im in maps.items():
        if k in ('sam','birefnet','depth','bisenet','dino') or not w(k):continue
        ink=1-gray(im)
        if k in ('flux','sd','pix2pix'):
            # Broad generative dark regions must not erase structural detail.
            smooth=gray(im.convert('L').filter(ImageFilter.GaussianBlur(max(2,min(im.size)/60))))
            ink=np.clip((smooth-gray(im))*3,0,1)
            artistic.append((ink,w(k)))
        else:structural.append((ink,w(k)))
    def consensus(items):
        if not items:return np.zeros_like(src)
        a=np.stack([x for x,_ in items]);v=np.array([v for _,v in items]);return np.average(a,axis=0,weights=v)
    if not structural and not artistic:raise ValueError('No successful drawing engines')
    base=consensus(structural);art=consensus(artistic)
    # Preserve strong structural lines, but require agreement for weaker texture.
    peak=np.maximum.reduce([x*min(v,1) for x,v in structural]) if structural else art
    lines=np.clip(.65*base+.35*peak+.25*art,0,1)
    lines*=1+.12*np.clip(local+face,0,1)
    if 'depth' in maps:src=np.clip(src+(gray(maps['depth'])-.5)*.10*w('depth'),0,1)
    files=[]
    for title,pct,cut in [('Fine',7,.34),('Balanced',16,.30),('Bold',26,.27)]:
        shadows=np.zeros_like(valid)
        if w('shadows') and valid.any():
            threshold=np.percentile(src[valid],min(70,pct*w('shadows')))
            shadows=(src<threshold)&(face<.45)
        ink=((lines>=cut)|shadows)&valid
        Image.fromarray(np.where(ink,0,255).astype('uint8')).save(out/(title+'.png'));files.append(title+'.png')
    return files
