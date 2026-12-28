"""Material-specific measured mark ranges and advisory analysis, not tool operating settings."""
from pathlib import Path
import math,json,os,tempfile
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from .core import scale_for,physical,mask_image
DEFAULTS=[f"Tapered diamond {x:g} mm" for x in (.5,.8,1,1.2,1.5,1.8,2,2.5,3,4)]+["Dremel 7103","Dremel 7134"]
MATERIALS=("Clear glass","Blue glass","Amber glass","Frosted glass")
COLORS=[(36,142,159),(199,90,140),(113,91,181),(66,151,101),(174,123,48),(75,114,202),(204,86,50),(118,164,57),(163,86,162),(73,153,190),(218,136,55),(107,103,151)]
def default_tools():return [dict(name=n,minimum=None,maximum=None,gap=None,notes="") for n in DEFAULTS]
def validate_tools(rows):
    if not isinstance(rows,list) or not rows or len(rows)>100:raise ValueError("Invalid tool list.")
    names=set()
    for r in rows:
        n=r.get("name")
        if not isinstance(n,str) or not n.strip() or n in names or len(n)>100:raise ValueError("Tool names must be unique.")
        names.add(n)
        lo,hi,gap=(r.get(k) for k in ("minimum","maximum","gap"))
        for v in (lo,hi,gap):
            if v is not None and (type(v) not in (float,int) or not math.isfinite(v) or v<=0):raise ValueError("Measured widths must be positive.")
        if (lo is None)!=(hi is None) or lo is not None and hi<lo:raise ValueError("Enter both minimum and maximum measured width, or leave both blank.")
        if not isinstance(r.get("notes",""),str):raise ValueError("Invalid notes.")
    return rows
class Library:
    def __init__(self,path):
        self.path=Path(path);self.data={}
        if self.path.is_file():
            obj=json.loads(self.path.read_text("utf8"))
            if obj.get("version")!=1:raise ValueError("Unsupported Toolroom calibration.")
            self.data=obj["materials"]
            for v in self.data.values():validate_tools(v)
    def rows(self,material):
        import copy
        return copy.deepcopy(self.data.get(material,default_tools()))
    def save(self,material,rows):
        import copy
        validate_tools(rows);candidate=copy.deepcopy(self.data);candidate[material]=copy.deepcopy(rows)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,t=tempfile.mkstemp(dir=self.path.parent);os.close(fd)
        try:
            Path(t).write_text(json.dumps({"version":1,"materials":candidate},indent=2),encoding="utf8");os.replace(t,self.path);self.data=candidate
        finally:Path(t).unlink(missing_ok=True)

def runs(mask,axis,bounded=False):
    """Length of contiguous foreground runs; optionally require ink on both sides."""
    a=mask if axis==1 else mask.T
    out=np.zeros(a.shape,np.int32)
    for y,row in enumerate(a):
        e=np.flatnonzero(np.diff(np.r_[False,row,False]))
        for x,b in zip(e[::2],e[1::2]):
            if not bounded or x>0 and b<len(row):out[y,x:b]=b-x
    return out if axis==1 else out.T

def analyze(doc,tools):
    validate_tools(tools);mm=scale_for(doc.ink.shape,doc.width,doc.height)
    width=np.minimum(runs(doc.ink,0),runs(doc.ink,1))*mm
    g0=runs(~doc.ink,0,True);g1=runs(~doc.ink,1,True)
    gp=np.where((g0>0)&(g1>0),np.minimum(g0,g1),np.maximum(g0,g1));gap=gp*mm
    assigned=np.full(doc.ink.shape,-1,np.int16)
    # Match the closest center of an observed range; no diameter substitution.
    error=np.full(doc.ink.shape,np.inf,np.float32)
    measured=[(i,r) for i,r in enumerate(tools) if r["minimum"] is not None]
    for i,r in measured:
        lo,hi=r["minimum"],r["maximum"];dist=np.abs(width-(lo+hi)/2)
        valid=doc.ink&(width>=lo)&(width<=hi)&(dist<error)
        assigned[valid]=i;error[valid]=dist[valid]
    insufficient=doc.ink&(assigned<0)
    limits=[r["gap"] for _,r in measured if r.get("gap") is not None]
    tight=(gp>0)&(gap<min(limits)) if limits else np.zeros(doc.ink.shape,bool)
    overlay=np.full((*doc.ink.shape,3),255,np.uint8);overlay[doc.ink]=[65,65,65] if not measured else [222,51,83]
    for i,r in measured:overlay[assigned==i]=COLORS[i%len(COLORS)]
    overlay[tight]=[255,184,50]
    stats=dict(mm_per_pixel=mm,ink_pixels=int(doc.ink.sum()),measured_tools=len(measured),unmatched_ink=int(insufficient.sum()) if measured else None,
               tight_gap_pixels=int(tight.sum()) if limits else None,minimum_tested_gap_mm=min(limits) if limits else None,
               widths_percentiles_mm=[float(x) for x in np.percentile(width[doc.ink],[10,50,90])] if doc.ink.any() else [],
               assignments=[{"name":r["name"],"pixels":int((assigned==i).sum()),"minimum":r["minimum"],"maximum":r["maximum"],"gap":r.get("gap")} for i,r in enumerate(tools)],
               material=doc.material,print_size_inches=[doc.width,doc.height],method="Axis-aligned contiguous run estimate; diagonal/curved strokes and dense fills may be overestimated. No automatic physical suitability certification.")
    return Image.fromarray(overlay),stats

def coupon():
    # Known nominal test marks printed at 600 dpi; measure the actual engraved result separately.
    dpi=600;w,h=6,4;im=Image.new("L",(w*dpi,h*dpi),255);d=ImageDraw.Draw(im)
    steps=[.15,.25,.4,.6,.8,1,1.5,2,3,4]
    font=ImageFont.load_default(size=42)
    for i,v in enumerate(steps):
        y=120+i*205;x=420;k=max(1,round(v*dpi/25.4))
        d.text((60,y-30),f"{v:g} mm",fill=0,font=font);d.line((x,y,x+1100,y),fill=0,width=k)
        d.rectangle((1900,y,2200,y+70),fill=0);d.rectangle((2201+k,y,2501+k,y+70),fill=0)
    # 25.4 mm / one inch scale bar
    d.line((420,2250,1020,2250),fill=0,width=4);d.line((420,2220,420,2280),fill=0,width=4);d.line((1020,2220,1020,2280),fill=0,width=4)
    d.text((1080,2220),"25.4 mm scale check",fill=0,font=font)
    return im,w,h,steps
