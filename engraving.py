"""Understudy engraving study. Input is an isolated portrait with transparency."""
import argparse
from pathlib import Path
import os
import numpy as np
from PIL import Image, ImageOps, ImageFilter, ImageDraw

def blur(a,r):
    im=Image.fromarray(np.clip(a,0,255).astype('uint8'))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r)),dtype=np.float32)

def render(photo):
    im=ImageOps.exif_transpose(photo).convert('RGBA')
    a=np.asarray(im.getchannel('A'))>125
    if not a.any():
        raise ValueError("Empty alpha mask")
    def limits(m):
        v=np.flatnonzero(m>m.max()*.025)
        return int(v[0]),int(v[-1])+1
    x,X=limits(a.sum(0))
    y,Y=limits(a.sum(1))
    im=im.crop((x,y,X,Y))
    s=900/max(im.size)
    im=ImageOps.expand(im.resize(tuple(round(k*s) for k in im.size),Image.Resampling.LANCZOS),36)
    mask=blur(im.getchannel('A'),2.6)>128
    raw=np.asarray(im.convert('L'),dtype=np.float32)
    def smooth(r):
        return blur(raw*mask,r)*255/np.maximum(1,blur(mask*255,r))
    lo,hi=np.percentile(raw[mask],[3,94])
    def scale(v):
        return np.clip((v-lo)*215/max(30,hi-lo)+20,0,255)
    g,m,b=map(scale,(smooth(2.4),smooth(6),smooth(18)))
    shine=(scale(raw)>g+24)&(scale(raw)>100)
    ink=((m-g>13)|(b-g>33)|(g<56)) & ~shine
    ink=blur(ink*255,1.9)>115
    gy,gx=np.gradient(g)
    strength=np.hypot(gy,gx)
    ink |= (strength>4.8) & (g<m) & (g>m-strength*2.0)
    boundary=mask & (blur(mask*255,3)<195)
    # Tangents of the local luminance structure, smoothed across short strokes.
    dy,dx=np.gradient(m)
    def field(z):
        return blur(128+z*16,13)-blur(128-z*16,13)
    angle=.5*np.arctan2(field(2*dx*dy),field(dx*dx-dy*dy))+np.pi/2
    angle=np.where(np.hypot(dx,dy)>.36,angle, np.arctan2(dy,dx)+np.pi/2)
    paper=Image.new('L',im.size,255)
    pen=ImageDraw.Draw(paper)
    rng=np.random.default_rng(11)
    clear=blur((ink|~mask)*255,3)<5
    weight=np.clip((160-m)/110,0,1)*np.clip((b-m+18)/35,0,1)
    for j in range(10,im.height-10,6):
        for i in range(10,im.width-10,6):
            u,v=i+int(rng.integers(5)),j+int(rng.integers(5))
            if not clear[v,u] or rng.random()>weight[v,u]: continue
            t=angle[v,u]+rng.normal(0,.09)
            length=rng.uniform(6,14)
            p,q=np.cos(t)*length,np.sin(t)*length
            pen.polygon([(u-p,v-q),(u-np.sin(t),v+np.cos(t)),(u+p,v+q),(u+np.sin(t),v-np.cos(t))],fill=0)
    black=mask & (ink|boundary|((np.asarray(paper)==0)&clear))
    black=(blur(black*255,1.0)>89) & mask
    black &= (blur(black*255,3)>37) | boundary
    return Image.fromarray(np.where(black,0,255).astype('uint8'))

if __name__=='__main__':
    root=Path(__file__).resolve().parent
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('photo',type=Path,nargs='?',default=root/'output/banjo_isolated_quality.png')
    parser.add_argument('--out',type=Path,default=Path('Banjo-Engraving.png'))
    args=parser.parse_args()
    with Image.open(args.photo) as photo:
        result=render(photo)
    result.save(args.out)
    print(args.out.resolve())
    if os.name=='nt':
        os.startfile(str(args.out.resolve()))
