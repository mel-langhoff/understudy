"""Local reference catalog. Built-in keys never change; custom guides are additive."""
from pathlib import Path
import hashlib, re, tempfile, os
from PIL import Image, ImageOps

ROOT=Path(__file__).resolve().parent/'user_guides27'
CUSTOM=re.compile(r'custom-([a-z]+)-([0-9a-f]{12})-([A-Za-z0-9_ -]{1,64})')
ALIASES={'02-Couple':'Sarel & Me'}
def slug(group):return group.lower().replace(' ','')
def custom_keys(group):
    if not group or group=='Photo only':return ()
    return tuple(sorted(p.stem for p in ROOT.glob('*.png') if (m:=CUSTOM.fullmatch(p.stem)) and m[1]==slug(group)))
def custom_path(key):
    return str(ROOT/(key+'.png')) if isinstance(key,str) and CUSTOM.fullmatch(key) else None
def label(key):
    if key in ALIASES:return ALIASES[key]
    m=CUSTOM.fullmatch(key or '')
    return m[3].replace('_',' ') if m else (key[3:].replace('-',' ') if key else 'No guide')
def import_reference(group,source,name):
    from .subjects18 import GROUPS
    from .portrait import guide
    if group not in GROUPS or group=='Photo only':raise ValueError('Choose a subject category first.')
    safe=re.sub(r'[^A-Za-z0-9_ -]','',name).strip()[:64]
    if not safe:raise ValueError('Enter a reference name (letters or numbers).')
    with Image.open(source) as f:
        im=ImageOps.exif_transpose(f).convert('RGBA')
        canvas=Image.new('RGBA',im.size,'white');canvas.alpha_composite(im)
        im=canvas.convert('RGB')
    im.thumbnail((1536,1536),Image.Resampling.LANCZOS)
    key='custom-'+slug(group)+'-'+hashlib.sha256(str(im.size).encode()+im.tobytes()).hexdigest()[:12]+'-'+safe
    ROOT.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=ROOT,suffix='.png',delete=False) as f:tmp=Path(f.name)
    try:
        im.save(tmp);guide(tmp)
        os.replace(tmp,ROOT/(key+'.png'))
    finally:tmp.unlink(missing_ok=True)
    return key
