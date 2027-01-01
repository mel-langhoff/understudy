"""Local display animation: character frames plus non-interactive canvas effects."""
from pathlib import Path
import math,random,time
from PIL import Image,ImageTk,ImageSequence

ASSETS=Path(__file__).parent/"assets"
MODES=("idle","dance","rain","smoke","wine","bling")
LABELS={"idle":"OFF DUTY","dance":"LITTLE G ON THE DANCE FLOOR","rain":"MAKE IT RAIN","smoke":"SMOKE BREAK","wine":"CHEERS, DARLING","bling":"ABSOLUTE LUXURY"}
DURATIONS={"dance":4.5,"rain":5.0,"smoke":4.0,"wine":4.0,"bling":3.5}
def command(text):
    t=" ".join(text.strip().lower().split()).rstrip("!.?")
    if t.startswith("al, "):t=t[4:]
    if t.startswith("alphonse, "):t=t[10:]
    return {"/dance":"dance","dance":"dance","do a dance":"dance","/rain":"rain","make it rain":"rain","/smoke":"smoke","smoke":"smoke","/wine":"wine","drink wine":"wine","drink some wine":"wine","have some wine":"wine","cheers":"wine","sip wine":"wine","/bling":"bling","/surprise":"surprise","surprise me":"surprise"}.get(t)

class Scene:
    def __init__(self,clock=time.monotonic,rng=None):
        self.clock=clock;self.rng=rng or random.Random();self.mode="idle";self.start=self.clock()
        self.next_auto=self.start+24;self.auto=True;self.paused=False
    def begin(self,mode):
        if mode=="surprise":mode=self.rng.choice(tuple(DURATIONS))
        if mode not in MODES:raise ValueError("Unknown animation.")
        self.mode=mode;self.start=self.clock();self.next_auto=self.start+26
        return mode
    def tick(self):
        now=self.clock()
        if self.paused:return self.mode,0.0
        if self.mode!="idle" and now-self.start>=DURATIONS[self.mode]:
            self.mode="idle";self.start=now
        if self.auto and self.mode=="idle" and now>=self.next_auto:self.begin("surprise")
        return self.mode,max(0,now-self.start)
    def pause(self,value):
        self.paused=bool(value)
        if self.paused:self.mode="idle";self.start=self.clock()
        else:self.start=self.clock();self.next_auto=self.start+24

class Animator:
    """Canvas picture scaled only for display; GIFs decoded once and resized on layout change."""
    def __init__(self,canvas,badge):
        self.canvas=canvas;self.badge=badge;self.scene=Scene();self.rng=random.Random(28)
        self.originals={};self.frames={};self.size=(0,0);self.last_key=None;self.closed=False;self.resize_job=None
        self.base_bg=canvas.cget("background")
        # Illustrated Green Room portrait; original performance GIFs stay intact.
        self.illustrated=(ASSETS/"alphonse-illustrated.png").is_file()
        idle_file="alphonse-illustrated.png" if self.illustrated else "alphonse-cash.png"
        for name,file in (("idle",idle_file),("dance","alphonse-dance.gif"),("wine","alphonse-wine.gif")):
            path=ASSETS/file
            if not path.is_file() and name=="idle":path=ASSETS/"alphonse-off-duty.png"
            if path.is_file():
                with Image.open(path) as im:
                    self.originals[name]=[(f.convert("RGBA").copy(),max(40,int(f.info.get("duration",125)))) for f in ImageSequence.Iterator(im)]
        if "idle" not in self.originals:raise RuntimeError("Missing Green Room character art.")
        self.sprite=canvas.create_image(0,0,anchor="center")
        self.bills=[(self.rng.random(),self.rng.random(),self.rng.uniform(.12,.36),self.rng.uniform(-1,1)) for _ in range(30)]
        self.sparkles=[(self.rng.random(),self.rng.random(),self.rng.random()*6.28) for _ in range(14)]
        canvas.bind("<Configure>",self.resize)
        self.job=canvas.after(50,self.update)
    def resize(self,_event=None):
        if self.resize_job is not None:self.canvas.after_cancel(self.resize_job)
        self.resize_job=self.canvas.after(100,self.build_cache)
    def build_cache(self):
        self.resize_job=None;w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        if w<25 or h<25:return
        self.size=(w,h);self.frames.clear();self.last_key=None
        for name,original in self.originals.items():
            out=[]
            for im,d in original:
                small=im.copy();small.thumbnail((max(1,w-12),max(1,h-12)),Image.Resampling.LANCZOS)
                out.append((ImageTk.PhotoImage(small,master=self.canvas),d,small.size))
            self.frames[name]=out
        self.draw()
    def trigger(self,mode):
        if self.scene.paused:self.scene.pause(False)
        self.scene.begin(mode)
        self.draw()
    def update(self):
        if self.closed:return
        try:
            self.draw()
            self.job=self.canvas.after(50,self.update)
        except Exception:
            if not self.closed:raise
    def draw(self):
        if not self.frames or self.closed:return
        c=self.canvas;w,h=self.size;mode,t=self.scene.tick()
        name=mode if mode in self.frames else "idle";frames=self.frames[name]
        total=sum(x[1] for x in frames)
        ms=(int(t*1000)%total) if not self.scene.paused else 0
        index=0
        for i,(_,duration,_) in enumerate(frames):
            if ms<duration:index=i;break
            ms-=duration
        photo,_,size=frames[index]
        key=(name,index)
        if key!=self.last_key:c.itemconfigure(self.sprite,image=photo);self.last_key=key
        dx=dy=0
        if not self.scene.paused and name=="idle":
            dy=math.sin(t*2.3)*1.8
            if mode=="rain":dx=math.sin(t*7)*3
            if mode=="smoke" and self.illustrated:dy-=math.sin(t*2)*2.5
            if mode=="bling":dy-=abs(math.sin(t*5))*7
            if mode=="dance":dx=math.sin(t*9)*9;dy-=abs(math.sin(t*10))*9
        c.coords(self.sprite,w/2+dx,h/2+dy)
        self.badge.configure(text=LABELS[mode])
        c.delete("effect")
        if self.scene.paused:return
        # Original cash piles are in the art; flying bills are decorative canvas animation.
        if mode=="rain":
            for a,b,s,angle in self.bills:
                x=(a*w+math.sin(t*2+angle)*18)%w;y=((b+t*s)%1.15-.10)*h
                tilt=math.sin(t*4+angle)*5
                c.create_polygon(x-10,y-5,x+10,y-5+tilt,x+9,y+5+tilt,x-11,y+5,fill="#77b98b",outline="#e0e9a7",width=1,tags="effect")
                c.create_text(x,y+tilt/2,text="$",fill="#1d573b",font=("Segoe UI",8,"bold"),tags="effect")
        if mode in ("idle","smoke") and not self.illustrated:
            # Wavy translucent-looking curls above the cigarette; no source file changes.
            left=w/2-size[0]/2+dx;top=h/2-size[1]/2+dy
            for j in range(4 if mode=="idle" else 8):
                phase=(t*.55+j*.27)%1
                x=left+size[0]*.13+math.sin(phase*8+j)*4
                y=top+size[1]*(.34-.25*phase)
                shade=("#ae9ca9","#93818d","#776572","#61515f")[min(3,int(phase*4))]
                c.create_line(x,y,x+6,y-7,x-2,y-14,x+5,y-22,fill=shade,width=max(1,2-int(phase)),smooth=True,tags="effect")
        if mode=="smoke" and self.illustrated:
            cx=w/2-size[0]/2+dx+size[0]*.758
            cy=h/2-size[1]/2+dy+size[1]*.372
            r=1.0+1.2*abs(math.sin(t*4.5))
            c.create_oval(cx-r,cy-r,cx+r,cy+r,fill="#ffbd8a",outline="",tags="effect")
        if mode=="bling":
            for a,b,phase in self.sparkles:
                x=a*w;y=b*h;r=2+5*abs(math.sin(t*4+phase))
                c.create_line(x-r,y,x+r,y,fill="#ffdf91",width=2,tags="effect")
                c.create_line(x,y-r,x,y+r,fill="#ffe4b8",width=2,tags="effect")
    def close(self):
        self.closed=True
        for job in (self.job,self.resize_job):
            if job is not None:
                try:self.canvas.after_cancel(job)
                except Exception:pass
