"""Six compact personal style inputs, preserving the full first reference."""
from pathlib import Path
import hashlib
from PIL import Image
from .guide_library import ITEMS,path
from .portrait import guide,DIRECTION

def preflight(schema):
    node=schema['ReferenceMultiLatent']['input']
    fields={**node.get('required',{}),**node.get('optional',{})}
    spec=fields.get('images',[])
    ok=all(fields.get('images.image'+str(i),[None])[0]=='IMAGE' for i in range(1,7))
    if len(spec)>1 and spec[0]=='COMFY_AUTOGROW_V3':
        t=spec[1].get('template',{})
        names=t.get('names',[])
        fields2=t.get('input',{})
        im=fields2.get('optional',{}).get('image') or fields2.get('required',{}).get('image')
        ok=bool(im and im[0]=='IMAGE' and t.get('min',1)<=7<=t.get('max',len(names))
                and (t.get('prefix')=='image' or all('image'+str(i) in names for i in range(7))))
    if not ok:raise ValueError('All six needs seven ReferenceMultiLatent image slots. Choose one guide instead.')
    res=fields.get('resolution',[])
    if len(res)<2 or not isinstance(res[1],dict) or not any(x.get('key')=='keep resolution' for x in res[1].get('options',[])):
        raise ValueError('All six needs keep resolution to limit GPU load. Choose one guide instead.')

def prompt(settings,default):
    note=settings.prompt_text.strip()
    if note==default:note=''
    base=DIRECTION if settings.portrait else 'Render the photograph as one clean, two-tone black ink stencil on white. '
    return (base+' Image 1 exclusively determines subjects, expressions, pose, objects and composition. '
        'Images 2 through 7 are six independent examples of engraving technique. Borrow only the shared '
        'line weight, tapered curves, rhythm of solid shadows and carved white highlights. '
        'Never import people, scenery, accessories, lettering or signatures from those examples. '
        'Produce one image of the source. No collage or panels. '+note).strip()

def prepare(folder):
    samples=[]
    for i,key in enumerate(ITEMS,1):
        source=path(key)
        im=guide(source)
        size=tuple(max(16,round(v*192/max(im.size)/16)*16) for v in im.size)
        im=im.resize(size,Image.Resampling.LANCZOS)
        dest=folder/f'style-reference-{i:02d}-{key}.png'
        im.save(dest)
        samples.append((im,dict(slot='images.image'+str(i),file=dest.name,name=ITEMS[key][0],
             source=Path(source).name,size=list(size),sha256=hashlib.sha256(dest.read_bytes()).hexdigest())))
    if len(samples)!=6 or len({r['sha256'] for _,r in samples})!=6:raise ValueError('Need six distinct personal guides.')
    return samples
