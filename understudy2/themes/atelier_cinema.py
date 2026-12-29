"""Playback of pre-rendered, genuinely multi-frame silent animation clips.
Only Qt/Pillow already used by Understudy; bounded decoded-frame cache.
No ffmpeg or network access needed to play the local animated GIF assets.
"""
from bisect import bisect_right
from collections import OrderedDict
from pathlib import Path
import json,time
from PySide6.QtCore import QRectF,QTimer,Qt,QSize
from PySide6.QtGui import QPixmap,QImage,QPainter,QPainterPath,QColor,QPen
from PySide6.QtWidgets import QWidget,QSizePolicy

ASSETS=Path(__file__).resolve().parent/"atelier_assets"
INDEX=ASSETS/"alphonse_cinema.json"
def read_index(path=INDEX):
    try:
        data=json.loads(path.read_text("utf8"))
        if data.get("version")!=1 or not isinstance(data.get("clips"),dict) or not isinstance(data.get("themes"),dict):return {"clips":{},"themes":{}}
        return data
    except (OSError,ValueError,TypeError):return {"clips":{},"themes":{}}

class Clip:
    def __init__(self,path):
        from PIL import Image,ImageSequence
        self.frames=[];self.ends=[];self.total=0.
        with Image.open(path) as im:
            if im.format!="GIF" or not 2<=getattr(im,"n_frames",1)<=120:raise ValueError("Not a multi-frame GIF.")
            if max(im.size)>2048 or min(im.size)<10:raise ValueError("Unsupported frame size.")
            for frame in ImageSequence.Iterator(im):
                duration=max(40,min(2000,int(frame.info.get("duration",125))))/1000
                rgba=frame.convert("RGBA")
                rgba.thumbnail((512,512),Image.Resampling.LANCZOS)
                w,h=rgba.size
                pic=QImage(rgba.tobytes(),w,h,w*4,QImage.Format.Format_RGBA8888).copy()
                pix=QPixmap.fromImage(pic)
                if pix.isNull():raise ValueError("Invalid clip frame.")
                self.frames.append(pix);self.total+=duration;self.ends.append(self.total)
        if self.total<=0:raise ValueError("Clip duration invalid.")
    def frame(self,elapsed,loop=True):
        if loop:elapsed=max(0.,elapsed)%self.total
        else:elapsed=max(0.,min(elapsed,self.total-1e-8))
        return self.frames[min(len(self.frames)-1,bisect_right(self.ends,elapsed))]
    def bytes_estimate(self):return sum(p.width()*p.height()*4 for p in self.frames)

class ClipBank:
    def __init__(self,folder=ASSETS,index=None,max_bytes=48*1024*1024):
        self.folder=Path(folder);self.index=read_index(self.folder/"alphonse_cinema.json") if index is None else index
        self.cache=OrderedDict();self.missing=set();self.max_bytes=max_bytes
    def key(self,theme,action):
        themes=self.index.get("themes",{})
        return themes.get(theme,{}).get(action) or themes.get("shared",{}).get(action)
    def duration(self,theme,action):
        key=self.key(theme,action)
        if not key:return None
        entry=self.index.get("clips",{}).get(key,{})
        return (entry.get("duration_ms",0)/1000 or None) if isinstance(entry,dict) else None
    def load(self,key):
        if not key or key in self.missing:return None
        if key in self.cache:
            self.cache.move_to_end(key);return self.cache[key]
        entry=self.index.get("clips",{}).get(key,{})
        filename=entry.get("file","") if isinstance(entry,dict) else ""
        if not filename.startswith("al_cinema_") or not filename.endswith(".gif") or Path(filename).name!=filename:
            self.missing.add(key);return None
        try:clip=Clip(self.folder/filename)
        except (OSError,ValueError,RuntimeError,TypeError,ImportError):
            self.missing.add(key);return None
        while self.cache and sum(x.bytes_estimate() for x in self.cache.values())+clip.bytes_estimate()>self.max_bytes:
            self.cache.popitem(last=False)
        if clip.bytes_estimate()<=self.max_bytes:self.cache[key]=clip
        return clip
    def actions(self,theme):
        keys=dict(self.index.get("themes",{}).get("shared",{}));keys.update(self.index.get("themes",{}).get(theme,{}))
        return tuple(k for k in keys if k not in ("idle","work","entrance"))

def bank(m):
    if not hasattr(m,"_cinema_bank"):m._cinema_bank=ClipBank()
    return m._cinema_bank

def enabled(m):
    return m.pet.store.value("cinema/enable",True,type=bool)

def set_enabled(m,on):
    m.pet.store.setValue("cinema/enable",bool(on));m.pet.store.sync();m.update()

def movies_only(m):
    return m.pet.store.value("cinema/automatic_only",True,type=bool)
def set_movies_only(m,on):
    m.pet.store.setValue("cinema/automatic_only",bool(on));m.pet.store.sync()
def has_movie(m,action):
    b=bank(m);k=b.key(theme_of(m),action)
    entry=b.index.get("clips",{}).get(k,{})
    return bool(k and k not in b.missing and (b.folder/entry.get("file","")).is_file())
def theme_of(m):
    if getattr(m,"_cottage_mode",False):return "cottage"
    if getattr(m,"_beach_mode",False):return "beach"
    return "trap" if getattr(m,"_trap_outfit",False) else "deco"

def duration(m,action):
    if not enabled(m) or not m.motion or not m.isVisible() or getattr(m,"_costume","")=="Stunna shades":return None
    # Validate the actual file on first use. A missing or corrupt asset falls
    # back to the previous timed performance, not a phantom movie.
    c=bank(m).load(bank(m).key(theme_of(m),action))
    return c.total if c else None

def fit(src,box):
    s=min(box.width()/src.width(),box.height()/src.height())
    return QRectF(box.center().x()-src.width()*s/2,box.center().y()-src.height()*s/2,src.width()*s,src.height()*s)

def draw_clip(widget,pix):
    if pix is None or pix.isNull() or min(widget.width(),widget.height())<35:return False
    p=QPainter(widget);p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
    r=QRectF(widget.rect()).adjusted(4,4,-4,-4);path=QPainterPath();path.addRoundedRect(r,9,9);p.setClipPath(path)
    src=QRectF(pix.rect());dest=fit(src,r);p.fillPath(path,QColor("#251B29") if widget.palette().window().color().lightness()<128 else widget.palette().window().color())
    p.drawPixmap(dest,pix,src);p.setClipping(False);p.setPen(QPen(QColor("#91A889" if getattr(widget,"_cottage_mode",False) else "#9B827F"),1));p.setBrush(Qt.BrushStyle.NoBrush);p.drawRoundedRect(r,9,9);p.end()
    if hasattr(widget,"_bird_rect"):widget._bird_rect=dest
    return True

def paint_cinema(m):
    """True only when the exact current act has an available rendered clip."""
    if not hasattr(m,"choreo") or not enabled(m) or getattr(m,"_costume","")=="Stunna shades":return False
    th=theme_of(m);k=m.choreo.action;now=time.monotonic()
    if not m.motion:
        # Motion-off preserves static theme outfit; cottage uses a frozen frame.
        if th!="cottage":return False
        k="idle"
    if m.reaction.working and m.motion:
        if not m._life.flag("artist"):return False
        k="work"
    # A held nap should stay asleep rather than switch to normal idle playback.
    if getattr(m._life,"sleeping",False) and k=="idle":k="life_nap"
    c=bank(m).load(bank(m).key(th,k))
    if not c:return False
    elapsed=0 if not m.motion else (now if k in ("idle","work") else max(0.,now-m.choreo.start))
    pix=c.frame(elapsed,loop=k in ("idle","work"))
    m._cinema_current=(th,k)
    return draw_clip(m,pix)

def paint_cottage_base(m):
    """Fallback/frozen cottage portrait for unfilmed acts, including Motion off."""
    c=bank(m).load(bank(m).key("cottage","idle"))
    if c:return draw_clip(m,c.frame(0,False))
    # Installer requires an idle movie. This is only a damaged-file fallback.
    return False

class CinemaArt(QWidget):
    def __init__(self,key,motion,parent=None):
        super().__init__(parent);self.bank=ClipBank();self.clip=self.bank.load(key);self.motion=bool(motion)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(240);self.start=time.monotonic()
        self.timer=QTimer(self);self.timer.setInterval(40);self.timer.timeout.connect(self.update)
    def sizeHint(self):return QSize(570,380)
    def showEvent(self,event):
        super().showEvent(event);self.start=time.monotonic()
        if self.motion and self.clip:self.timer.start()
    def hideEvent(self,event):
        self.timer.stop();super().hideEvent(event)
    def paintEvent(self,event):
        if self.clip:draw_clip(self,self.clip.frame(time.monotonic()-self.start if self.motion else 0))

def entrance_available(theme):
    b=ClipBank();key=b.key(theme,"entrance")
    return bool(key and (ASSETS/b.index["clips"][key]["file"]).is_file())

def build_entrance(splash,theme,preview=False):
    from PySide6.QtWidgets import QApplication,QFrame,QLabel,QVBoxLayout,QProgressBar,QPushButton
    from .atelier_pet import PetState
    b=ClipBank();k=b.key(theme,"entrance")
    if not k:return False
    screen=QApplication.primaryScreen();g=screen.availableGeometry() if screen else None
    splash.setFixedSize(min(640,g.width()-24) if g else 640,min(580,g.height()-32) if g else 580)
    splash._cinema_entrance=True
    splash._cinema_theme=theme
    root=QVBoxLayout(splash);root.setContentsMargins(10,10,10,10)
    card=QFrame();card.setObjectName("atelierCard");root.addWidget(card)
    lay=QVBoxLayout(card);lay.setContentsMargins(14,10,14,10)
    title=QLabel("Understudy");title.setObjectName("atelierTitle");title.setAlignment(Qt.AlignmentFlag.AlignCenter);lay.addWidget(title)
    pet=PetState();art=CinemaArt(k,pet.flag("motion") and pet.store.value("cinema/enable",True,type=bool),card);lay.addWidget(art,1);splash._cinema_art=art
    msg="Alphonse is tending his little garden!" if theme=="cottage" else "Lifeguard Alphonse is on duty!"
    caption=QLabel(msg);caption.setAlignment(Qt.AlignmentFlag.AlignCenter);caption.setWordWrap(True);lay.addWidget(caption)
    splash.grill=QProgressBar();splash.grill.setRange(0,100 if preview else 0);splash.grill.setTextVisible(False);lay.addWidget(splash.grill)
    if preview:splash.grill.setValue(100)
    splash._atelier_skip=QPushButton("Close preview" if preview else "Open workspace");splash._atelier_skip.setEnabled(preview)
    lay.addWidget(splash._atelier_skip,0,Qt.AlignmentFlag.AlignHCenter)
    return True
