"""Optional CPU inspection and editing; never called by the default generator."""
from pathlib import Path
import json, os, tempfile, uuid, time
from PIL import Image, ImageFilter, ImageChops
import numpy as np

def library(root):return Path(root)/'backstage/output/icon-gold-studio'
def recipes(root):return library(root)/'_recipes27'
def save_recipe(root,name,settings,proof,folder=None):
    if not name.strip():raise ValueError('Enter a recipe name.')
    target=recipes(root);target.mkdir(parents=True,exist_ok=True)
    data={'name':name.strip()[:100],'settings':settings,'proof':proof,'created':time.time(),'favorite':str(folder) if folder else None}
    path=target/(uuid.uuid4().hex+'.json')
    with tempfile.NamedTemporaryFile(dir=target,delete=False) as f:
        tmp=Path(f.name);f.write(json.dumps(data,ensure_ascii=False,indent=2).encode('utf8'))
    try:os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)
    return path

def list_recipes(root):
    out=[]
    for p in recipes(root).glob('*.json'):
        try:
            data=json.loads(p.read_text('utf8'))
            if not isinstance(data.get('name'),str) or not isinstance(data.get('settings'),dict) or not isinstance(data.get('proof'),dict):continue
            out.append(data)
        except (OSError,ValueError,TypeError,AttributeError):continue
    return sorted(out,key=lambda r:(str(r.get('name')).lower(),str(r.get('created'))))

def takes(root):
    out=[]
    paths=sorted(library(root).glob('*/report.json'),key=lambda p:p.parent.name,reverse=True)
    for p in paths:
        try:
            r=json.loads(p.read_text('utf8'))
            if r.get('status')!='complete' or not (p.parent/'proof.png').is_file() or not (p.parent/'raw.png').is_file():continue
            r['local_folder']=str(p.parent);out.append(r)
        except (OSError,ValueError,AttributeError):continue
    return out

def patch_ink(base,box,weight=0,smooth=0):
    from .crop24 import valid_box
    if not valid_box(box,base.size) or weight not in range(-2,3) or smooth not in (0,1,2):
        raise ValueError('Select a valid region and adjustment.')
    if not weight and not smooth:return base.crop(box).convert('RGB')
    # Filter on the full canvas so edges between selection and remainder
    # don't create artificially padded filter boundaries. Only paste the region.
    im=base.convert('L')
    if smooth:im=im.filter(ImageFilter.MedianFilter(2*smooth+1))
    if weight:im=im.filter((ImageFilter.MinFilter if weight>0 else ImageFilter.MaxFilter)(2*abs(weight)+1))
    return im.crop(box).convert('RGB')

def print_metrics(im,width):
    if width<=0:raise ValueError('Print width must be positive.')
    gray=im.convert('L');h=gray.histogram();n=gray.width*gray.height
    gray_pct=1-(h[0]+h[255])/n
    binary=gray.point(lambda v:0 if v<128 else 255)
    black=np.asarray(binary)==0
    # A 3x3 opening removes ink too narrow to contain a 3x3 square.
    restored=np.asarray(binary.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3)))==0
    thin=float(np.count_nonzero(black & ~restored)/max(1,np.count_nonzero(black)))
    return {'width':im.width,'height':im.height,'dpi':im.width/width,'ink':float(black.mean()),'gray':gray_pct,
            'thin_fraction':thin,'three_pixel_mm':3*25.4*width/im.width}

def marked_direction(kind,description,box,size):
    x,y,r,b=box;w,h=size
    # Coordinates deliberately described as original-photo coordinates, not
    # latent/final crop coordinates. This is advisory prompt text only.
    return ('Preserve '+kind+': '+description.strip()+'. Original-photo area approximately '
            +f'{100*x/w:.0f}–{100*r/w:.0f}% across and {100*y/h:.0f}–{100*b/h:.0f}% down; '
            +'preserve the visible source feature only, never copy it from the style example.')
