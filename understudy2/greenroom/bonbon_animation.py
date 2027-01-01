"""One consistent illustrated raven for every Bonbon animation. No old 3D GIFs."""
from pathlib import Path
import tkinter as tk
from PIL import Image,ImageTk
import math,time,random
from .lounge_animation import Scene,command
class Animator:
    def __init__(self,canvas,badge):
        self.canvas=canvas;self.badge=badge;self.scene=Scene();self.closed=False
        self.art=Image.open(Path(__file__).parent/"assets"/"bonbon-raven.png").convert("RGBA")
        self.sprite=canvas.create_image(0,0,anchor="center");self.photo=None;self.size=None
        self.resize_job=None;self.job=canvas.after(70,self.draw)
    def trigger(self,mode):
        if self.scene.paused:self.scene.pause(False)
        self.scene.begin(mode)
    def draw(self):
        if self.closed:return
        c=self.canvas;w,h=c.winfo_width(),c.winfo_height()
        if w>25 and h>25:
            size=(w,h)
            if size!=self.size:
                im=self.art.copy();im.thumbnail((max(1,w-25),max(1,h-25)),Image.Resampling.LANCZOS)
                self.photo=ImageTk.PhotoImage(im,master=c);self.artsize=im.size;self.size=size;c.itemconfigure(self.sprite,image=self.photo)
            mode,t=self.scene.tick();dx=0;dy=0 if self.scene.paused else math.sin(t*2)*2
            if not self.scene.paused:
                if mode=="dance":dx=math.sin(t*8)*7;dy=-abs(math.sin(t*8))*7
                if mode=="wine":dy=-abs(math.sin(t*3))*4
                if mode=="rain":dx=math.sin(t*3)*4
            c.coords(self.sprite,w/2+dx,h/2+dy);c.delete("effect")
            labels={"idle":"At home","dance":"Little happy dance","rain":"Cherry shower","smoke":"Smoke break","wine":"Cheers, darling","bling":"Golden sparkles"}
            # Don't overwrite the thinking badge set by the chat controller.
            if "THINKING" not in str(self.badge.cget("text")).upper():self.badge.configure(text=labels.get(mode,"At home"))
            if not self.scene.paused and mode in ("bling","rain"):
                for n in range(12):
                    x=(n*.618%1)*w;y=((n*.373+t*.12)%1)*h;r=2+3*abs(math.sin(t*3+n))
                    color="#b51d43" if mode=="rain" else "#bd9655"
                    if mode=="rain":c.create_oval(x-r,y-r,x+r,y+r,fill=color,outline="",tags="effect")
                    else:
                        c.create_line(x-r,y,x+r,y,fill=color,width=2,tags="effect")
                        c.create_line(x,y-r,x,y+r,fill=color,width=2,tags="effect")
            if not self.scene.paused and mode=="smoke":
                aw,ah=self.artsize;x=w/2-aw/2+dx+aw*.758;y=h/2-ah/2+dy+ah*.372;r=1.5+abs(math.sin(t*5))
                c.create_oval(x-r,y-r,x+r,y+r,fill="#fa9a63",outline="",tags="effect")
        self.job=c.after(70,self.draw)
    def close(self):
        self.closed=True
        try:self.canvas.after_cancel(self.job)
        except tk.TclError:pass
