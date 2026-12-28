"""Non-destructive binary working copy with local edit and protection masks."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from .analysis import binary_ink,image_of,grow

class EditSession:
    def __init__(self,image,threshold=128):
        self.source=Image.alpha_composite(Image.new("RGBA",image.size,"white"),image.convert("RGBA")).convert("RGB")
        self.ink=binary_ink(image,threshold)
        self.threshold=threshold
        self.undo=[]; self.redo=[]
        self.selection=None
        self.protection=np.zeros_like(self.ink)
        self.selection_only=False
        self.revision=0

    @property
    def image(self):return image_of(self.ink)

    def box(self,rect):
        w,h=self.source.size
        x,y,u,v=map(int,rect)
        x,u=sorted((max(0,min(w,x)),max(0,min(w,u))))
        y,v=sorted((max(0,min(h,y)),max(0,min(h,v))))
        if x>=u or y>=v:raise ValueError("Select a nonempty rectangle.")
        return x,y,u,v

    def set_selection(self,rect):
        self.selection=self.box(rect) if rect else None
        if self.selection is None:self.selection_only=False

    def protect_selection(self):
        if not self.selection:raise ValueError("Select a rectangle first.")
        x,y,u,v=self.selection;self.protection[y:v,x:u]=True

    def clear_protection(self):
        self.protection.fill(False)

    def apply(self,proposal,unrestricted=False):
        proposal=np.asarray(proposal,bool)
        if proposal.shape!=self.ink.shape:raise ValueError("Edit changed artwork dimensions.")
        # Every tool obeys the same exact edit mask.
        allowed=~self.protection
        if self.selection_only and not unrestricted:
            if not self.selection:raise ValueError("Select a rectangle first.")
            x,y,u,v=self.selection
            scope=np.zeros_like(allowed);scope[y:v,x:u]=True
            allowed=allowed & scope
        out=np.where(allowed,proposal,self.ink)
        n=int(np.count_nonzero(out!=self.ink))
        if n:
            self.undo.append(self.ink.copy())
            if len(self.undo)>30:del self.undo[0]
            self.redo.clear();self.ink=out;self.revision+=1
        return n

    def step(self,back=True):
        src,dst=(self.undo,self.redo) if back else (self.redo,self.undo)
        if not src:return False
        dst.append(self.ink.copy());self.ink=src.pop();self.revision+=1
        return True

    def rethreshold(self,threshold):
        proposal=binary_ink(self.source,threshold)
        n=self.apply(proposal)
        self.threshold=threshold
        return n

    def flood(self,x,y,black):
        h,w=self.ink.shape
        if not (0<=x<w and 0<=y<h):return 0
        # Restrict the connectivity itself, not only the final paste:
        # protected and nonselected pixels act as barriers.
        barrier=self.protection.copy()
        if self.selection_only:
            if not self.selection:raise ValueError("Select an edit rectangle.")
            a,b,c,d=self.selection
            scope=np.zeros_like(barrier);scope[b:d,a:c]=True;barrier|=~scope
        if barrier[y,x] or self.ink[y,x]==black:return 0
        code=np.where(self.ink,0,255).astype(np.uint8);code[barrier]=127
        im=Image.fromarray(code,"L").copy()
        ImageDraw.floodfill(im,(x,y),0 if black else 255,thresh=0)
        return self.apply(np.asarray(im)<128)

    def smooth(self):
        gray=image_of(self.ink).convert("L").filter(ImageFilter.MedianFilter(3))
        return self.apply(np.asarray(gray)<128)

    def offset(self,amount_mm,sampling):
        return self.apply(grow(self.ink,amount_mm,sampling))

    def specks(self,area_pixels,black=True):
        selected=self.ink if black else ~self.ink
        small, count=small_components(selected,area_pixels,ignore_border=not black)
        result=self.ink.copy();result[small]=not black
        return self.apply(result),count

    def replace_rectangle(self,patch):
        if not self.selection:raise ValueError("Select a rectangle first.")
        x,y,u,v=self.selection
        patch=np.asarray(patch,bool)
        if patch.shape!=(v-y,u-x):raise ValueError("Text patch does not match selection.")
        proposal=self.ink.copy();proposal[y:v,x:u]=patch
        return self.apply(proposal)

def small_components(mask,limit,ignore_border=False):
    """4-connected run-length union-find; no SciPy/OpenCV requirement."""
    mask=np.asarray(mask,bool)
    if not np.isfinite(limit) or limit<0:raise ValueError("Invalid component area.")
    h,w=mask.shape
    parent=[];area=[];border=[];runs=[];previous=[]
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    def join(i,j):
        a,b=root(i),root(j)
        if a==b:return
        if area[a]<area[b]:a,b=b,a
        parent[b]=a;area[a]+=area[b];border[a]|=border[b]
    for y,row in enumerate(mask):
        edges=np.flatnonzero(np.diff(np.r_[False,row,False]))
        current=[];p=0
        for a,b in zip(edges[::2],edges[1::2]):
            a,b=int(a),int(b);i=len(parent);parent.append(i);area.append(b-a)
            border.append(y in (0,h-1) or a==0 or b==w)
            current.append((a,b,i));runs.append((y,a,b,i))
            while p<len(previous) and previous[p][1]<=a:p+=1
            q=p
            while q<len(previous) and previous[q][0]<b:
                join(i,previous[q][2]);q+=1
        previous=current
    out=np.zeros_like(mask);accepted=set()
    for y,a,b,i in runs:
        r=root(i)
        if area[r]<=limit and not (ignore_border and border[r]):
            out[y,a:b]=True;accepted.add(r)
    return out,len(accepted)
