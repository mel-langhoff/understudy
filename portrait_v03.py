"""Understudy portrait lab. Place beside understudy_v02.py."""
import json, hashlib, tempfile, os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
import numpy as np
from PIL import Image, ImageOps, ImageTk, ImageFilter
from understudy_v02 import Engine, ROOT, open_image, flatten, MODELS, normalize

def blur(a,r):
    return np.asarray(Image.fromarray(np.clip(a,0,255).astype('uint8')).filter(
        ImageFilter.GaussianBlur(r)),dtype=np.float32)

class Portrait:
    def __init__(self,photo,engine,cut=True,models=True):
        source=engine.isolate(photo) if cut else photo
        box=source.getchannel('A').getbbox()
        if not box:
            raise ValueError("No subject found. Retry without automatic isolation.")
        self.box=box
        source=source.crop(box)
        source.thumbnail((1024,1024),Image.Resampling.LANCZOS)
        self.mask=np.asarray(source.getchannel('A'))>=100
        if self.mask.sum()<16:
            raise ValueError('Subject too small.')
        self.original=flatten(source)
        rgb=np.asarray(source.convert('RGB'),dtype=np.float32)
        # Use chromatic detail on strongly tinted portraits as well as luminance.
        y=.6*np.asarray(source.convert('L'),dtype=np.float32)+.4*rgb.max(axis=2)
        lo,hi=np.percentile(y[self.mask],[2,98])
        tone=np.clip((y-lo)/max(hi-lo,1),0,1)**.72*255
        tone[~self.mask]=np.median(tone[self.mask])
        smooth=blur(tone,1.6)
        local=smooth-blur(smooth,17)
        self.shadow=blur(.60*smooth+50+.85*local,1.3)
        self.depth=np.percentile(self.shadow[self.mask],np.arange(61))
        self.detail=blur(tone,1)-blur(tone,4)
        boosted=np.clip(smooth+local*.65,0,255).astype('uint8')
        boosted[~self.mask]=255
        self.light=Image.fromarray(boosted).convert('RGB')
        self.lines=np.full(self.mask.shape,255,dtype='float32')
        if models:
            maps=normalize([engine.draw(self.light,name,res) for name,res in MODELS])
            self.lines=sum(weight*np.asarray(im.resize(source.size,Image.Resampling.LANCZOS),
                        dtype=np.float32) for weight,im in zip((.6,.25,.15),maps))
        mask=Image.fromarray(self.mask.astype('uint8')*255)
        self.border=self.mask & (np.asarray(mask.filter(ImageFilter.MinFilter(5)))==0)

    def render(self,shadows=24,lines=55,detail=30):
        ink=self.border.copy()
        if lines: ink |= self.lines < 60+1.65*lines
        if shadows: ink |= self.shadow < self.depth[shadows]
        if detail: ink |= self.detail < -(33-.30*detail)
        ink &= self.mask
        return Image.fromarray(np.where(ink,0,255).astype('uint8'))

def save(folder,lab,settings,source_hash,options):
    folder.mkdir(parents=True,exist_ok=True)
    out=Path(tempfile.mkdtemp(dir=folder,prefix='portrait-'))
    stencil=lab.render(**settings)
    stencil.save(out/'stencil.png')
    ImageOps.colorize(stencil,'#720078','white').save(out/'purple.png')
    lab.original.save(out/'subject.png')
    lab.light.save(out/'tone.png')
    data=dict(version='0.3',purpose='evaluation_only',source_group=source_hash,
              crop=lab.box,settings=settings,options=options)
    (out/'settings.json').write_text(json.dumps(data,indent=2))
    return out

def main():
    app=tk.Tk()
    app.withdraw()
    path=filedialog.askopenfilename(title="Understudy / Choose original portrait")
    if not path:return
    photo=open_image(path)
    digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
    cut=messagebox.askyesno('Subject isolation','Remove the background? Choose Yes for an original portrait. Choose No to keep the whole frame.')
    models=True
    engine=Engine()
    print('Preparing portrait once. Keep this window open.',flush=True)
    while True:
        try:
            lab=Portrait(photo,engine,cut,models)
            break
        except Exception as exc:
            if models and messagebox.askyesno('Processing failed',f'{exc}\nTry a basic preview without ONNX or background removal?'):
                models=cut=False
            else:
                return
    app.title('UNDERSTUDY   /   Portrait lab 0.3')
    bg='#191620'
    app.configure(bg=bg)
    w=min(1100,app.winfo_screenwidth()-70)
    h=min(800,app.winfo_screenheight()-115)
    app.geometry(f'{w}x{h}')
    app.deiconify()
    bar=tk.Frame(app,bg=bg)
    bar.pack(side='bottom',fill='x',pady=8)
    status=tk.Label(app,text='Left   Subject      /      Right   Stencil',bg=bg,fg='white')
    status.pack(side='top',pady=6)
    panes=[tk.Label(app,bg=bg) for i in range(2)]
    for pane in panes:pane.pack(side='left',expand=True)
    def show(label,image):
        pic=ImageOps.contain(image,(max(60,w//2-20),max(60,h-180)))
        label.photo=ImageTk.PhotoImage(pic)
        label.config(image=label.photo)
    show(panes[0],lab.original)
    knobs={}
    def settings():return {k:v.get() for k,v in knobs.items()}
    def refresh(*args):
        show(panes[1],lab.render(**settings()))
    for name,limit,start in [('shadows',60,24),('lines',100,55),('detail',100,30)]:
        v=tk.IntVar(value=start if models or name!='lines' else 0)
        knobs[name]=v
        slider=tk.Scale(bar,variable=v,label=name.title(),from_=0,to=limit,orient='horizontal',
                        bg=bg,fg='white',troughcolor='#584963',highlightthickness=0,command=refresh)
        slider.pack(side='left',expand=True,fill='x',padx=5)
        if name=='lines' and not models:slider.config(state='disabled')
    def export(bench):
        folder=ROOT/'output'/'portraits'
        if bench:
            sibling=ROOT.parent/'rehearsal'
            if not sibling.is_dir():
                messagebox.showerror('Rehearsal','Expected rehearsal beside understudy. Use Save PNG instead.')
                return
            folder=sibling/'datasets'/'benchmarks'
        try:
            dest=save(folder,lab,settings(),digest,dict(isolate=cut,onnx=models))
        except OSError as e:
            messagebox.showerror('Save failed',str(e))
            return
        print('Saved',dest)
        status.config(text=str(dest))
        if os.name=='nt':os.startfile(str(dest))
    buttons=tk.Frame(bar,bg=bg)
    buttons.pack(side='right',padx=8)
    for name,flag in [('Save PNG',False),('Save benchmark',True)]:
        tk.Button(buttons,text=name,bg='#f3cb73',relief='flat',command=lambda b=flag:export(b)).pack(fill='x',pady=2)
    refresh()
    app.mainloop()

if __name__=='__main__':main()
