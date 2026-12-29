"""Icon Gold 10.0 · optional single-region generation and masked revisions."""
import json,uuid
from pathlib import Path
from PIL import Image,ImageChops,ImageDraw,ImageFilter
from . import engine

def rgb(path):
    with Image.open(path) as im:return im.convert("RGB")

def crop_box(box,size):
    w,h=size
    l,t,r,b=map(int,box)
    if not (0<=l<r<=w and 0<=t<b<=h and min(r-l,b-t)>=24):
        raise ValueError("Drag across the whole face, including some hair and chin.")
    d=min(w,h,round(max(r-l,b-t)*1.25))
    if d<max(r-l,b-t):raise ValueError("Select a smaller area around one face.")
    x=min(w-d,max(0,(l+r-d)//2));y=min(h-d,max(0,(t+b-d)//2))
    return x,y,x+d,y+d

def sample(prepared,box,size):
    w,h=size
    l,t,r,b=box
    region=(l*prepared.width/w,t*prepared.height/h,r*prepared.width/w,b*prepared.height/h)
    edge=max(32,min(1536,round(max(region[2]-region[0],region[3]-region[1]))))
    return prepared.resize((edge,edge),Image.Resampling.LANCZOS,box=region)

def redraw(root,folder,photo,seed,strength,cfg,style,emit,cancel,generator=None,all_six=False):
    settings=engine.Settings(edge=512,seed=seed,steps=16,cfg=cfg,strength=strength,
        denoise=.81,remove_background=False,auto_frame=False,visual_style=style,all_six=all_six,
        prompt_text=("Redraw this exact cropped facial detail in place as a two-tone hand-cut engraving. "
        "Preserve the crop boundaries, face tilt, eye opening, gaze, natural asymmetry and mouth width and opening. "
        "Keep actual eye highlights and the natural lip seam. Closed lips remain closed; any teeth visible in the source retain their spacing. "
        "Use sparse black ink on white skin, crisp lids, subtle nostrils, a clear lower lip and smooth tapered lines. "
        "No gray shading, decorative marks, heavy makeup, hatching or frame."))
    if cancel():raise InterruptedError("Cancelled")
    folder=Path(folder)
    result=(generator or engine.generate)(root,photo,settings,lambda msg:emit(str(msg),getattr(msg,"percent",99 if msg.startswith("Artwork saved") else 0),100),cancel=cancel,detail_parent=folder/'detail-jobs')
    if cancel():raise InterruptedError("Cancelled")
    result=Path(result)
    if json.loads((result/'report.json').read_text('utf8')).get('status')!='review':
        raise ValueError("Detail output was blank or unusable. Original retained.")
    im=rgb(result/'raw.png')
    if im.size!=(512,512):raise ValueError("Unexpected detail canvas")
    return im,result

def position(detail,side,dx=0,dy=0,zoom=100):
    n=max(1,round(side*zoom/100)); x=(side-n)//2+dx;y=(side-n)//2+dy
    canvas=Image.new('RGB',(side,side),'white')
    canvas.paste(detail.resize((n,n),Image.Resampling.LANCZOS),(x,y))
    return canvas

def paint(mask,start,end,radius,erase=False):
    draw=ImageDraw.Draw(mask);color=0 if erase else 255
    draw.line((start,end),fill=color,width=2*radius+1)
    for x,y in (start,end):draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill=color)

def blend(base,patch,mask):
    if base.size!=patch.size or mask.size!=base.size:raise ValueError("Mismatched crop dimensions.")
    soft=ImageChops.multiply(mask,mask.filter(ImageFilter.GaussianBlur(max(.55,mask.width/180))))
    return Image.composite(patch,base,soft)

def revision(folder,base,box,detail,mask,params,job):
    if not mask.getbbox():raise ValueError("Paint over the parts to keep first.")
    patch=position(detail,mask.width,*params)
    change=blend(base.crop(box),patch,mask)
    if not ImageChops.difference(base.crop(box),change).getbbox():raise ValueError("No artwork changed.")
    result=base.copy();result.paste(change,box)
    dest=Path(folder)/'detail-revisions'/uuid.uuid4().hex[:12];dest.mkdir(parents=True)
    result.save(dest/'selected.png');base.save(dest/'before.png');mask.save(dest/'mask.png')
    (dest/'settings.json').write_text(json.dumps(dict(box=box,offset_zoom=params,job=str(job)),indent=2),'utf8')
    return result,dest

def matching(root,source):
    path=Path(root)/'backstage/output/icon-gold-studio'
    for f in sorted(path.glob('*/report.json'),reverse=True):
        try:
            r=json.loads(f.read_text('utf8'));folder=f.parent
            if r.get('status')!='complete' or not (folder/'prepared.png').exists():continue
            if not Path(r['raw']).resolve().is_relative_to(folder.resolve()):continue
            original=rgb(folder/'source.png')
            if original.size!=source.size or ImageChops.difference(original,source.convert('RGB')).getbbox():continue
            raw=rgb(r['raw'])
            if raw.size!=rgb(folder/'reference.png').size:continue
            r['folder']=str(folder)
            return r,raw
        except (OSError,ValueError,KeyError,TypeError):continue
    raise ValueError("No saved Icon Gold take matches this exact Studio photo. Generate once or open the original photo used for that take.")

def manual_revision(folder,base,box,edited):
    if edited.size!=base.crop(box).size:raise ValueError("Unexpected editing dimensions")
    mask=ImageChops.difference(base.crop(box),edited)
    if not mask.getbbox():raise ValueError("Draw or erase a mark first.")
    result=base.copy();result.paste(edited,box)
    dest=Path(folder)/'detail-revisions'/uuid.uuid4().hex[:12];dest.mkdir(parents=True)
    base.save(dest/'before.png');result.save(dest/'selected.png')
    mask.convert('L').save(dest/'changes.png')
    (dest/'settings.json').write_text(json.dumps(dict(box=box,mode='hand edit')),'utf8')
    return result,dest

def revisions(folder):
    root=Path(folder)/'detail-revisions'
    return sorted(root.glob('*/revision.json'),key=lambda f:f.stat().st_mtime,reverse=True)

def read_revision(folder,path,size):
    p=Path(path).resolve()
    if not p.is_relative_to((Path(folder)/'detail-revisions').resolve()):raise ValueError("Revision outside run")
    r=json.loads(p.read_text('utf8'))
    im=rgb(p.parent/'selected.png')
    if im.size!=size:raise ValueError("Revision dimensions differ")
    r.update(folder=str(folder),raw=str(p.parent/'selected.png'),detail_revision=str(p.parent))
    return r,im
