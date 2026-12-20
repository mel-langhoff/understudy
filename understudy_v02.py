"""Understudy v0.2. Run from Understudy's environment. No changes to main.py."""
import argparse, json, tempfile, os
from pathlib import Path
import numpy as np
from PIL import Image, ImageEnhance, ImageOps, ImageDraw

ROOT=Path(__file__).resolve().parent
MODELS=(("anime",512),("opensketch",768),("contour",768))
CROWN="efa4d11ec71e08ba254936e8bf1554ca94816a2c55b704e3bc706c839f665e99"
DEFAULT=(.60,.25,.15,180)
PRESETS=[DEFAULT]+[(a,b,c,t) for a,b,c in [(1,0,0),(0,1,0),(0,0,1),(.60,.25,.15),(.3,.5,.2)] for t in (110,145,175,205)]

def open_image(path):
    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert("RGBA")

def flatten(img):
    bg=Image.new("RGB",img.size,"white")
    bg.paste(img,mask=img.getchannel("A"))
    return bg

class Engine:
    def __init__(self):
        self.sessions={}
        self.cutout=None

    def isolate(self,img):
        if img.getchannel("A").getextrema()[0]<255:
            return img
        from rembg import remove,new_session
        if self.cutout is None:
            self.cutout=new_session('u2net')
        return remove(img.convert('RGB'),session=self.cutout).convert('RGBA')

    def draw(self,image,model,resolution):
        # Same channels, white padding and normalization as the supplied main.py.
        import onnxruntime as ort
        if model not in self.sessions:
            self.sessions[model]=ort.InferenceSession(str(ROOT/'models'/f'{model}.onnx'),
                providers=['CPUExecutionProvider'])
        resized=image.copy()
        resized.thumbnail((resolution,resolution))
        w,h=resized.size
        padded=Image.new('RGB',((w+7)//8*8,(h+7)//8*8),'white')
        padded.paste(resized)
        x=np.asarray(padded,dtype=np.float32).transpose(2,0,1)[None]/255.
        line=self.sessions[model].run(['lines'],{'image':x})[0][0,0]
        if not np.isfinite(line).all() or line.shape!=(padded.height,padded.width):
            raise ValueError(f'Unexpected model output for {model}')
        return Image.fromarray(np.clip(line*255,0,255).astype('uint8')).crop((0,0,w,h))

    def process(self,img,keep=False,training=False):
        subject=img if keep else self.isolate(img)
        box=subject.getchannel('A').getbbox()
        if not box:
            raise ValueError("Empty subject mask. Try --keep-background.")
        cropped=flatten(subject.crop(box))
        lines=[]
        for name,size in MODELS:
            line=self.draw(cropped,name,size)
            if training:
                # Undo the crop on the same pixel canvas as the target stencil.
                canvas=Image.new('L',img.size,255)
                canvas.paste(line.resize(cropped.size,Image.Resampling.LANCZOS),box[:2])
                line=canvas
            lines.append(line)
        return cropped,normalize(lines)

def normalize(lines):
    size=lines[-1].size
    return [x.resize(size,Image.Resampling.LANCZOS) if x.size!=size else x for x in lines]

def cached(folder):
    lines=[]
    for model,res in MODELS:
        options=[p for p in folder.glob(model+'_*') if p.stem.split('_')[-1].isdigit()
                 and p.suffix.lower() in ('.png','.webp')]
        if not options:
            raise ValueError(f"No {model} drawing in {folder}")
        path=min(options,key=lambda p:abs(int(p.stem.split('_')[-1])-res))
        print('Reusing',path.name)
        lines.append(open_image(path).convert('L'))
    return normalize(lines)

def render(lines,preset):
    a,b,c,t=preset
    x,y,z=lines
    mix=Image.blend(x,y,b/(a+b)) if a+b else z
    mix=Image.blend(mix,z,c)
    return ImageEnhance.Contrast(mix).enhance(1.5).point(lambda v:255 if v>t else 0)

def compare(images,labels,path):
    sheet=Image.new('RGB',(320*len(images),368),'#1b1821')
    draw=ImageDraw.Draw(sheet)
    for i,(img,label) in enumerate(zip(images,labels)):
        draw.text((320*i+14,10),label,fill='white',font_size=15)
        sheet.paste(ImageOps.pad(img.convert('RGB'),(310,320),color='white'),(320*i+5,38))
    sheet.save(path)

def grouping(base):
    tr,va=[json.loads((base/f'{k}.json').read_text(encoding='utf8')) for k in ('train','validation')]
    blocked={CROWN}|{r['source_group'] for r in tr+va if 'biggie' in r.get('notes','').lower()}
    tr,va=[[r for r in rows if r['source_group'] not in blocked] for rows in (tr,va)]
    groups=lambda rows:set(r['source_group'] for r in rows)
    if not tr or not va or groups(tr)&groups(va):
        raise ValueError('Need separate train and validation sources after benchmark exclusion.')
    return tr,va

def score(lines,target):
    ink=np.array(target)<128
    scores=[]
    for preset in PRESETS:
        pred=np.array(render(lines,preset))==0
        scores.append(2*int((ink&pred).sum())/max(1,int(ink.sum()+pred.sum())))
    return np.array(scores)

def tune(base,engine,out,keep):
    train,val=grouping(base)
    cache={}
    def evaluate(rows,chosen=None):
        by_photo={}
        for i,r in enumerate(rows):
            img=open_image(base/r['photo'])
            key=img.tobytes(),img.size
            if key not in cache:
                print('Processing',r['photo'],flush=True)
                cache[key]=engine.process(img,keep,training=True)[1]
            lines=cache[key]
            target=open_image(base/r['target']).convert('L')
            if target.size!=img.size:
                raise ValueError('Mismatched training dimensions')
            by_photo.setdefault(r['source_group'],[]).append(score(lines,target))
            if chosen is not None:
                compare([flatten(img),render(lines,DEFAULT),render(lines,chosen),target],
                    ['Prepared photo','Original hybrid','Tuned hybrid','Reference'],out/f'validation-{i+1}.png')
        print(len(rows),'pairs from',len(by_photo),'sources')
        return np.mean([np.mean(v,axis=0) for v in by_photo.values()],axis=0)
    print('Choosing settings on training photos only')
    train_scores=evaluate(train)
    idx=int(train_scores.argmax())
    best=PRESETS[idx]
    print('Validation')
    scores=evaluate(val,best)
    print(f'Validation ink Dice: default {scores[0]:.3f}, tuned {scores[idx]:.3f} (higher is better)')
    (out/'preset.json').write_text(json.dumps(dict(preset=best,keep_background=keep,
        training_dice=train_scores[idx],default_validation=scores[0],tuned_validation=scores[idx]),indent=2))
    return out/'validation-1.png'

def main():
    p=argparse.ArgumentParser()
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--cached',type=Path,help='Existing project containing three saved drawings')
    mode.add_argument('--tune',type=Path,help='Final Rehearsal dataset folder')
    mode.add_argument('--photo',type=Path)
    p.add_argument('--preset',type=Path)
    p.add_argument('--keep-background',action='store_true')
    p.add_argument('--no-open',action='store_true')
    args=p.parse_args()
    if not (args.cached or args.tune or args.photo):
        from tkinter import Tk,filedialog
        root=Tk()
        root.withdraw()
        name=filedialog.askopenfilename(title='Understudy - Select a photo or isolated PNG')
        root.destroy()
        if not name:return
        args.photo=Path(name)
    folder=ROOT/'output'/'v02'
    folder.mkdir(parents=True,exist_ok=True)
    out=Path(tempfile.mkdtemp(dir=folder,prefix='run-'))
    engine=Engine()
    if args.tune:
        path=tune(args.tune,engine,out,args.keep_background)
    else:
        preset=DEFAULT
        keep=args.keep_background
        if args.preset:
            cfg=json.loads(args.preset.read_text())
            preset=cfg['preset']
            keep=keep or cfg['keep_background']
        if args.cached:
            lines=cached(args.cached)
        else:
            cropped,lines=engine.process(open_image(args.photo),keep)
            cropped.save(out/'subject.png')
        for line,(name,res) in zip(lines,MODELS):
            line.save(out/f'{name}_{res}.png')
        path=out/'comparison.png'
        versions=[render(lines,(*preset[:3],t)) for t in (max(0,preset[-1]-35),preset[-1],min(255,preset[-1]+25))]
        for name,im in zip(('light','stencil','bold'),versions):
            im.save(out/f'{name}.png')
        ImageOps.colorize(versions[1],'#720078','white').save(out/'stencil_purple.png')
        compare(versions,['Lighter','Selected','Bolder'],path)
    print('Saved to',out)
    if os.name=='nt' and not args.no_open:
        os.startfile(str(path))

if __name__=='__main__':
    main()
