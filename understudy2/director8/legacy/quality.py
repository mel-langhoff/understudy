"""Native-pixel tonal validation; limited fallback Critic when SciPy is absent."""
from PIL import Image
import numpy as np

def fallback(ink):
    # Bounded binary connected-components pass, 8 connected, no SciPy required.
    a=np.array(ink,dtype=bool);h,w=a.shape;areas=[]
    for y,x in zip(*np.where(a)):
        if not a[y,x]:continue
        a[y,x]=False;todo=[(y,x)];n=0
        while todo:
            yy,xx=todo.pop();n+=1
            for i in range(max(0,yy-1),min(h,yy+2)):
                for j in range(max(0,xx-1),min(w,xx+2)):
                    if a[i,j]:a[i,j]=False;todo.append((i,j))
        areas.append(n)
    return {"implementation":"NumPy 256px fallback; not full Critic","components":len(areas),
            "tiny_ink_fraction":sum(n for n in areas if n<=2)/sum(areas) if areas else None}

def assess(path,source):
    with Image.open(path) as im:
        im=im.convert("RGB");size=im.size;a=np.asarray(im)
        ink=float((a.mean(2)<128).mean())
        bw=float(((a.max(2)<=20)|(a.min(2)>=235)).mean())
        strict=float(((a.max(2)==0)|(a.min(2)==255)).mean())
        color=float(((a.max(2).astype(int)-a.min(2))>18).mean())
        im.thumbnail((256,256),Image.Resampling.NEAREST);small=np.asarray(im.convert("L"))<128
    with Image.open(source) as im:ratio=im.width/im.height
    errors=[]
    if not .005<ink<.995:errors.append("Blank or nearly solid")
    if bw<.97 or color>.015:errors.append("Not a two-tone engraving")
    if abs((size[0]/size[1])/ratio-1)>.05:errors.append("Aspect ratio differs from source")
    m={"ink":ink,"near_bw":bw,"strict_bw":strict,"color_fraction":color,"errors":errors}
    try:
        from .critic_metrics import assess as critic
        stats=critic(path,source=source);stats["implementation"]="Recovered SciPy Critic"
    except Exception as e:
        stats=fallback(small);m["critic_dependency_note"]=str(e)
    m["critic"]=stats
    if stats["tiny_ink_fraction"] is not None and stats["tiny_ink_fraction"]>.20:errors.append("Excessive disconnected ink (heuristic)")
    return m

def visual_pass(r):return r["likeness"]>=4 and r["structure"]>=4 and r["engraving"]>=4 and r["decision"]=="keep"

def proofs(raw,out):
    with Image.open(raw) as im:gray=im.convert("L");a=np.asarray(gray)
    h=np.bincount(a.ravel(),minlength=256).astype(float);w=np.cumsum(h);s=np.cumsum(h*np.arange(256));n=w[-1]
    v=np.zeros(256);ok=(w>0)&(w<n);v[ok]=(s[-1]*w[ok]-s[ok]*n)**2/(w[ok]*(n-w[ok]))
    t=int(np.clip(np.argmax(v),55,200));p=out/"tonal-proof.png";gray.point(lambda x:0 if x<=t else 255).save(p)
    return p
