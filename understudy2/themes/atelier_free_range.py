"""BB3: Alphonse stays in his director's chair; all props are clipped to his rail."""
from pathlib import Path
import json, math, time
from PySide6.QtCore import Qt,QRectF,QPointF,QSize,QTimer
from .appearance import is_foreman
from .atelier_beach import is_beach,paint_mascot,BEACH_ACTS,BEACH_AUTO,BEACH_SECRETS,BEACH_ONLY,choose_theme
from PySide6.QtGui import QPainterPath,QPixmap,QPainter,QColor,QPen,QFont,QLinearGradient
from PySide6.QtWidgets import QWidget,QPushButton,QMenu,QSizePolicy,QScrollArea,QApplication
from .atelier_reactions import ReactionState,mount_chat
from .atelier_chair_motion import SeatMotion,DECO,TRAP,CLIPS,SURPRISE_ACTS,ALIASES,DURATIONS,AUTO
from .atelier_pet import SURPRISES,play_cue
from .atelier_life import LifeState,ACTS
from .atelier_life_ui import ActivityWatch,theme_key,build_life_menu
from .atelier_life_art import paint_life,life_pose
from .atelier_cottage import is_cottage,COTTAGE_ACTS,COTTAGE_AUTO
from . import atelier_cinema as cinema
DURATIONS.update({key:duration for key,(_,duration) in ACTS.items()})

ASSET=Path(__file__).resolve().parent/"atelier_assets"

def fit(src,box,bottom=False):
    f=min(box.width()/src.width(),box.height()/src.height())
    w,h=src.width()*f,src.height()*f
    return QRectF(box.center().x()-w/2,box.bottom()-h if bottom else box.center().y()-h/2,w,h)

def sources(name):
    try:return {k:QRectF(*v) for k,v in json.loads((ASSET/name).read_text("utf8")).items()}
    except (OSError,ValueError,TypeError):return {}

def build_stage_mascot(Base):
    class ChairMascot(Base):
        def __init__(self,parent=None):
            super().__init__(parent)
            now=time.monotonic()
            self.choreo=SeatMotion(now)
            self.choreo.auto=self.pet.store.value("chair/auto",True,type=bool)
            self.reaction=ReactionState()
            self._life=LifeState(self.pet.store,now)
            self._life_thumb=QPixmap()
            self._life_skip_release=False
            self._life_watch=ActivityWatch(self)
            self._sheet=QPixmap(str(ASSET/"alphonse_free_range.png"))
            self._sources=sources("alphonse_free_range.json")
            self._seated_sheet=QPixmap(str(ASSET/"alphonse_seated.png"))
            self._seated_sources=sources("alphonse_seated.json")
            self._print=QPixmap(str(ASSET/"leopard_large.jpg"))
            self._beach_pix=QPixmap(str(ASSET/"alphonse_beach.png"))
            self._bird_rect=QRectF();self._chair_rect=QRectF()
            self._entry_done=False
            self._next_secret=now+55
            if not self.motion:self.choreo.pause(now)
            self.setMinimumHeight(158)
            self.setMaximumHeight(276)
            self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
            self.setAccessibleName("Alphonse seated in his director's chair")
            self.setToolTip("Click Alphonse for a seated greeting. Open his menu for more acts.")
            # BB3 THEME SYNC: independent of the animation timer, including Motion off.
            self._outfit_watch=QTimer(self)
            self._outfit_watch.setInterval(250)
            self._outfit_watch.timeout.connect(self._sync_theme_outfit)
            self._outfit_watch.start()
        def sizeHint(self):return QSize(258,242)
        def minimumSizeHint(self):return QSize(196,158)
        def _sync_theme_outfit(self):
            # The normal Studio refresh changes his outfit immediately; this
            # fallback also covers settings-driven switches and a hidden rail.
            if bool(is_foreman()) != bool(self._foreman) or is_beach()!=getattr(self,"_beach_mode",False) or is_cottage()!=getattr(self,"_cottage_mode",False):
                panel=self.parentWidget()
                if getattr(panel,"mascot",None) is self and hasattr(panel,"refresh"):
                    panel.refresh()
                else:
                    self.refresh()
        def refresh(self):
            previous=self._costume
            beach=is_beach();cottage=is_cottage()
            theme_changed=bool(is_foreman()) != bool(self._foreman) or beach!=getattr(self,"_beach_mode",False) or cottage!=getattr(self,"_cottage_mode",False)
            self._beach_mode=beach;self._cottage_mode=cottage
            # A chosen wardrobe is temporary within one theme. Startup and
            # every theme switch restore the theme outfit, not yesterday's hat.
            if previous is None or theme_changed or beach or cottage:
                if self.pet.costume()!="Theme outfit":
                    self.pet.set_costume("Theme outfit")
            super().refresh()
            if self._costume=="Stunna shades":
                # Preserve wardrobe setting, but wear shades in the active theme's chair.
                self._trap_outfit=self._foreman
                self._pix=QPixmap(str(ASSET/("chair.png" if self._trap_outfit else "classic.png")))
            if beach:
                self._trap_outfit=False
                self.setAccessibleName("Alphonse on his beach ball")
                self.setToolTip("Click Alphonse for a wink. Open his menu for beach acts.")
            elif cottage:
                self._trap_outfit=False
                self.setAccessibleName("Alphonse in his cottage garden")
                self.setToolTip("Click Alphonse for a cottage greeting. Open his menu for garden activities.")
            else:
                self.setAccessibleName("Alphonse seated in his director's chair")
                self.setToolTip("Click Alphonse for a seated greeting. Open his menu for more acts.")
            if hasattr(self,"choreo") and (theme_changed or self._costume!=previous):
                # Prevent old-costume clips lingering. Keep any active worker
                # state and leave Motion off if the user paused the mascot.
                self._action=None;self.choreo.clear(time.monotonic())
                if hasattr(self,"_life"):
                    self._life.sleeping=self._life.waking=False
                    self._life_thumb=QPixmap()
                if self.reaction.working:self.choreo.command("work",time.monotonic())
            self.update()
        def set_auto(self,on):
            self.choreo.auto=bool(on)
            if not on:self._life.sleeping=self._life.waking=False
            self.pet.store.setValue("chair/auto",bool(on));self.pet.store.sync()
            self.choreo.next_idle=time.monotonic()+12
        def set_motion(self,on):
            super().set_motion(on)
            now=time.monotonic()
            # Keep worker bookkeeping even when the mascot is paused.
            self.choreo.working=self.reaction.working
            if on:self.choreo.resume(now)
            else:
                self.choreo.pause(now)
                self._life.sleeping=self._life.waking=False
                self._life_thumb=QPixmap()
        def showEvent(self,event):
            super().showEvent(event)
            if hasattr(self,"choreo") and self.motion:
                self.choreo.resume(time.monotonic())
                if not self._entry_done:
                    self._entry_done=True;self.react("opened")
        def hideEvent(self,event):
            if hasattr(self,"choreo"):self.choreo.clear(time.monotonic())
            if hasattr(self,"_life"):
                self._life.sleeping=self._life.waking=False
                self._life_thumb=QPixmap()
            super().hideEvent(event)
        def set_mood(self,mood):
            # The BB2 reaction controller owns timing, not legacy mood callbacks.
            super().set_mood(mood)
        def _start(self,key,automatic=False,force=False):
            if not self.motion or (self.reaction.working and not force):return False
            key=ALIASES.get(key,key)
            if self._beach_mode:key={"tea":"lemonade","tip":"wink"}.get(key,key)
            elif key in BEACH_ONLY:return False
            if key not in DURATIONS or not self._life.is_allowed(key,theme_key(self)):return False
            now=time.monotonic();self._action=None
            if key!="life_export":self._life_thumb=QPixmap()
            if not automatic and not force:
                self._life.note_activity(now)
                self._life.sleeping=self._life.waking=False
            if not automatic:
                self._last_activity=now
                self._next_secret=now+55
            self.choreo.working=self.reaction.working
            movie_duration=cinema.duration(self,key) if key!="work" else None
            clip=None if self._beach_mode or self._cottage_mode or movie_duration else CLIPS[bool(self._trap_outfit)].get(key)
            frames=self._load_clip(clip) if clip else []
            # Stunna wardrobe keeps its shades visible instead of switching to a
            # differently costumed prerecorded clip.
            if self._costume=="Stunna shades":frames=[]
            if frames:
                self._action=clip;self._action_start=now
            self.choreo.command(key,now,movie_duration or (sum(d for _,d in frames) if frames else None))
            if key in ACTS:self._life.remember(key)
            self.update();return True
        def play_action(self,action,automatic=False):
            secret=action if action in SURPRISES else None
            if secret:
                acts=COTTAGE_AUTO if self._cottage_mode else BEACH_SECRETS if self._beach_mode else SURPRISE_ACTS[bool(self._trap_outfit)]
                action=acts[SURPRISES.index(secret)%len(acts)]
            ok=self._start(action,automatic)
            if ok and secret:
                self.pet.reveal(secret)
                play_cue("surprise",self.pet.flag("sound"))
                panel=self.parentWidget()
                if hasattr(panel,"refresh_surprises"):panel.refresh_surprises()
            return ok
        def stage_action(self,action):return self.play_action(action)
        def make_rain(self):return self.play_action("rain") if self._trap_outfit else False
        def _greet(self):
            trick=self._life.tap(time.monotonic())
            self.play_action(trick or (COTTAGE_AUTO[0] if self._cottage_mode else "wink" if self._beach_mode else "tip"));self.clicked.emit()
        def mouseDoubleClickEvent(self,event):
            if event.button()==Qt.MouseButton.LeftButton and self._life.flag("gestures") and self.motion:
                self._life_skip_release=True
                self.play_action(self._life.tap(time.monotonic()) or "life_kiss")
                event.accept();return
            super().mouseDoubleClickEvent(event)
        def mouseReleaseEvent(self,event):
            if self._life_skip_release and event.button()==Qt.MouseButton.LeftButton:
                self._life_skip_release=False;event.accept();return
            super().mouseReleaseEvent(event)
        def capture_stencil(self,image):
            # A small ephemeral thumbnail only. No disk writes, no inference.
            self._life_thumb=QPixmap()
            if image is None or not self.motion or not self._life.flag("artist"):return
            try:
                from io import BytesIO
                mini=image.copy().convert("RGB");mini.thumbnail((110,110))
                buf=BytesIO();mini.save(buf,format="PNG")
                self._life_thumb.loadFromData(buf.getvalue())
            except (AttributeError,TypeError,ValueError,OSError,RuntimeError):pass
        def react(self,event):
            if not hasattr(self,"reaction"):return
            now=time.monotonic();cmd=self.reaction.trigger(event,now)
            if event in ("export_png","export_pdf"):self._life.export()
            if event in ("typing","sent","import","selected","compare","opening_tools"):self._life.note_activity(now)
            if event=="started":self._life.sleeping=self._life.waking=False
            if self._life.flag("artist"):
                if cmd and event in ("export_png","export_pdf"):cmd="life_export"
                elif cmd=="inspect":cmd="life_loupe"
            self.choreo.working=self.reaction.working
            if not cmd or not self.motion:
                if event in ("export_png","export_pdf"):self._life_thumb=QPixmap()
                return
            # Explicit BB2 events outrank autonomous acts, not generation itself.
            self._next_secret=now+55
            if cmd=="celebrate":cmd="rain" if self._trap_outfit else "applause"
            if cmd=="hop":cmd="cheer"
            self._start(cmd,force=True)
            # Prioritize until the visible reaction ends (including clip length).
            self.reaction.until=max(self.reaction.until, now+self.choreo.duration)
        def _advance(self):
            if not self.motion:return
            now=time.monotonic()
            self._action_frame(now)
            active=self.isVisible() and self.window().isActiveWindow() and not QApplication.activePopupWidget() and not QApplication.activeModalWidget()
            quiet=max(0.,now-self._life.activity)
            automatic=not self._hover and now>=self.reaction.until and active and quiet>=2.0
            # Let the existing controller expire acts and protect a worker first.
            self.choreo.tick(now,self._trap_outfit,False)
            if self.choreo.action!="life_export" and not self._life_thumb.isNull():self._life_thumb=QPixmap()
            extra=None
            films_only=cinema.enabled(self) and cinema.movies_only(self) and self._costume!="Stunna shades"
            allowed=(lambda key:cinema.has_movie(self,key)) if films_only else None
            if self.choreo.auto and automatic and not self.choreo.working and self.choreo.action=="idle":
                extra=self._life.special(now,theme_key(self),quiet,allowed=allowed)
            if extra:self.play_action(extra,automatic=True)
            if self._life.sleeping or (extra is not None):automatic=False
            pool=COTTAGE_AUTO if self._cottage_mode else BEACH_AUTO if self._beach_mode else AUTO[bool(self._trap_outfit)]
            if films_only:pool=tuple(k for k in pool if allowed(k))
            key=self.choreo.tick(now,self._trap_outfit,automatic and bool(pool),choices=pool)
            if key:self.play_action(key,automatic=True)
            if (self.choreo.auto and automatic and not self.choreo.working and self.choreo.action=="idle"
                and not films_only and self.pet.flag("beta") and self.pet.flag("idle_surprises") and now>=self._next_secret):
                self._next_secret=now+55;self.play_action(self.pet.random_surprise(),automatic=True)
            self.update()
        def paintEvent(self,event):
            self._cinema_current=None
            if cinema.paint_cinema(self):return
            if self._cottage_mode and cinema.paint_cottage_base(self):
                paint_life(self);return
            self._paint_base(event)
            paint_life(self)
        def _paint_base(self,event):
            if self._beach_mode:return paint_mascot(self)
            p=QPainter(self)
            p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
            w,h=self.width(),self.height()
            if min(w,h)<30:p.end();return
            now=time.monotonic();trap=bool(self._trap_outfit)
            gold=QColor("#ffc0eb" if trap else "#d5ae65")
            p.setClipRect(self.rect())
            if self._foreman and not self._print.isNull():
                # Cover, not contain: no missing strip at either edge.
                p.drawPixmap(QRectF(self.rect()),self._print,QRectF(self._print.rect()))
                p.fillRect(self.rect(),QColor(33,8,37,158))
            p.setPen(QPen(gold,1))
            for off in (4,9):p.drawRoundedRect(QRectF(off,off,w-2*off,h-2*off),5,5)
            floor=h-13
            p.setPen(QPen(QColor("#9b527d" if trap else "#6c5135"),1))
            p.drawLine(QPointF(12,floor),QPointF(w-12,floor))
            box=QRectF(10,10,w-20,h-23)
            frame=self._action_frame(now)
            if frame:
                pix,_,src=frame
                dest=fit(src,box,True)
                p.drawPixmap(dest,pix,src)
                self._bird_rect=dest
                p.end();return
            prefix="trap" if trap else "deco"
            bird=self._seated_sources.get(prefix)
            chair=self._sources.get(prefix+"_chair")
            if not bird or not chair or self._sheet.isNull() or self._seated_sheet.isNull():
                if not self._pix.isNull():
                    src=QRectF(self._pix.rect());self._bird_rect=fit(src,box,True)
                    if self.motion and self.choreo.action in ACTS:
                        angle,stretch=life_pose(self.choreo.action,self.choreo.progress(now),now-self.choreo.start)
                        p.save();p.translate(self._bird_rect.center());p.rotate(angle);p.scale(1,stretch)
                        p.drawPixmap(QRectF(-self._bird_rect.width()/2,-self._bird_rect.height()/2,self._bird_rect.width(),self._bird_rect.height()),self._pix,src);p.restore()
                    else:p.drawPixmap(self._bird_rect,self._pix,src)
                    if (self.motion and self._costume!="Stunna shades" and
                        (self.choreo.action in ("sleep","life_nap") or self._life.sleeping or
                         (self.choreo.action=="idle" and now%5.1>4.97))):
                        fallback_lids(p,self._bird_rect,trap)
                p.end();return
            ch=min(h*.51,w*.54*chair.height()/chair.width())
            cw=min(w*.78,ch*chair.width()/chair.height()*1.42)
            self._chair_rect=QRectF(w/2-cw/2,floor-ch,cw,ch)
            # The seat is ~54% down the chair; toes drape over its front.
            feet=self._chair_rect.top()+ch*.65
            bh=min(feet-13,h*.79,(w-34)*bird.height()/bird.width())
            bw=bh*bird.width()/bird.height()
            p.drawPixmap(self._chair_rect,self._sheet,chair)
            angle,stretch=self.choreo.pose(now)
            if self.choreo.action in ACTS:
                angle,stretch=life_pose(self.choreo.action,self.choreo.progress(now),now-self.choreo.start)
            self._bird_rect=QRectF(w/2-bw/2,feet-bh,bw,bh)
            p.save();p.translate(w/2,feet);p.rotate(angle);p.scale(1,stretch)
            b=QRectF(-bw/2,-bh,bw,bh)
            p.drawPixmap(b,self._seated_sheet,bird)
            if (self.motion and self._costume!="Stunna shades" and self.choreo.action!="shades"
                and (self.choreo.action in ("sleep","life_nap") or self._life.sleeping or now%4.8>4.69)):
                eyelids(p,b,trap)
            if self._costume=="Stunna shades" or self.choreo.action=="shades":
                shades(p,b,trap,now,self.choreo.progress(now),self._costume=="Stunna shades")
            if self.motion:
                effects(p,b,trap,"applause" if self.choreo.action in ("life_ovation","life_export") else self.choreo.action,self.choreo.progress(now),now-self.choreo.start)
            p.restore()
            # Draw the two wooden armrests in front of his wings. Chair art is
            # already transparent, so these crops are true foreground layers.
            for x0,x1 in ((0.,.19),(.81,1.)):
                y0,y1=.30,.58
                src=rect(chair,x0,y0,x1-x0,y1-y0)
                dest=rect(self._chair_rect,x0,y0,x1-x0,y1-y0)
                p.drawPixmap(dest,self._sheet,src)
            p.end()
    return ChairMascot

def pt(b,x,y):return QPointF(b.left()+b.width()*x,b.top()+b.height()*y)
def rect(b,x,y,w,h):return QRectF(b.left()+b.width()*x,b.top()+b.height()*y,b.width()*w,b.height()*h)
def star(p,x,y,r,color):
    path=QPainterPath();path.moveTo(x,y-r)
    for dx,dy in ((.22,-.22),(1,0),(.22,.22),(0,1),(-.22,.22),(-1,0),(-.22,-.22),(0,-1)):
        path.lineTo(x+dx*r,y+dy*r)
    p.fillPath(path,QColor(color))
def shades(p,b,trap,now,t,persistent):
    # Match the eye centres and their slope in each seated atlas.
    x1,y1,x2,y2=(.485,.394,.667,.351) if trap else (.407,.363,.696,.311)
    a,z=pt(b,x1,y1),pt(b,x2,y2)
    p.save()
    p.translate((a+z)/2);p.rotate(math.degrees(math.atan2(z.y()-a.y(),z.x()-a.x())))
    if not persistent:p.translate(0,-(1-min(1,t*7,(1-t)*7))*b.height()*.12)
    distance=math.hypot(z.x()-a.x(),z.y()-a.y())
    lens=distance*(.96 if trap else .91);height=lens*.66
    rim=QColor("#ff4eaf" if trap else "#e5b952")
    p.setPen(QPen(rim,max(1,lens*.065)));p.setBrush(QColor("#211229"))
    p.drawLine(QPointF(-distance*.5,0),QPointF(distance*.5,0))
    for cx in (-distance/2,distance/2):
        r=QRectF(cx-lens/2,-height/2,lens,height)
        p.drawRoundedRect(r,lens*.12,lens*.12)
        if trap:
            p.setPen(QPen(rim,max(1,lens*.085)))
            for frac in (.21,.40,.59,.78):
                p.drawLine(QPointF(r.left()+lens*.08,r.top()+height*frac),QPointF(r.right()-lens*.08,r.top()+height*frac))
        else:
            p.setPen(QPen(QColor("#f5e2ff"),1.6));p.drawLine(QPointF(r.left()+lens*.18,r.top()+height*.7),QPointF(r.left()+lens*.48,r.top()+height*.2))
        p.setPen(QPen(rim,max(1,lens*.065)))
    star(p,distance*.9,-height*.43,3+1.2*math.sin(now*8),"#fff2cb")
    p.restore()

def eyelids(p,b,trap):
    eyes=((.485,.394,.048,.047),(.667,.351,.042,.041)) if trap else ((.407,.363,.087,.062),(.696,.311,.077,.059))
    p.save()
    for x,y,rx,ry in eyes:
        r=rect(b,x-rx,y-ry,2*rx,2*ry)
        p.setBrush(QColor("#332139"));p.setPen(Qt.PenStyle.NoPen);p.drawEllipse(r)
        p.setPen(QPen(QColor("#ad77ae"),max(1,b.height()*.007)))
        p.drawArc(QRectF(r.left()+r.width()*.12,r.top()+r.height()*.36,r.width()*.76,r.height()*.4),180*16,180*16)
    p.restore()

def fallback_lids(p,b,trap):
    eyes=((.484,.332,.040,.054),(.607,.284,.036,.047)) if trap else ((.385,.263,.078,.046),(.649,.211,.066,.039))
    p.save()
    for x,y,rx,ry in eyes:
        r=rect(b,x-rx,y-ry,2*rx,2*ry)
        p.setBrush(QColor("#332139"));p.setPen(Qt.PenStyle.NoPen);p.drawEllipse(r)
        p.setPen(QPen(QColor("#ad77ae"),max(1,b.height()*.006)))
        p.drawArc(QRectF(r.left()+r.width()*.12,r.top()+r.height()*.36,r.width()*.76,r.height()*.4),180*16,180*16)
    p.restore()

def lifted_wing(p,b,x,y,angle,u):
    # A small feathered gesture, layered over the original seated portrait.
    p.save();p.translate(pt(b,x,y));p.rotate(angle)
    for i in range(4):
        path=QPainterPath();path.moveTo(1*u,9*u)
        path.cubicTo((-18+i*5)*u,(-1-i*2)*u,(-17+i*5)*u,(-22-i)*u,(-8+i*5)*u,(-23-i)*u)
        path.cubicTo((6+i*3)*u,(-16+i*2)*u,8*u,-3*u,1*u,9*u)
        grad=QLinearGradient(QPointF(-12*u,-23*u),QPointF(9*u,8*u))
        grad.setColorAt(0,QColor("#9a629f"));grad.setColorAt(.35,QColor("#604064"));grad.setColorAt(1,QColor("#29172e"))
        p.setPen(QPen(QColor("#4a2d50"),.65*u));p.setBrush(grad);p.drawPath(path)
    p.restore()

def bill(p,x,y,s,angle):
    p.save();p.translate(x,y);p.rotate(angle)
    p.setPen(QPen(QColor("#316c42"),1));p.setBrush(QColor("#b1eb9c"))
    p.drawRoundedRect(QRectF(-s,-s*.52,s*2,s*1.04),2,2)
    p.drawRect(QRectF(-s*.83,-s*.39,s*1.66,s*.78))
    p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor("#438b52"))
    p.drawEllipse(QPointF(0,0),s*.35,s*.37)
    p.setPen(QColor("#fffde7"));f=p.font();f.setPixelSize(max(7,int(s*.8)));f.setBold(True);p.setFont(f)
    p.drawText(QRectF(-s,-s*.5,2*s,s),Qt.AlignmentFlag.AlignCenter,"$")
    p.restore()

def effects(p,b,trap,k,t,age):
    x,y=pt(b,.83,.56).x(),pt(b,.83,.56).y()
    u=max(1,b.height()/150);ease=math.sin(math.pi*t)
    gold="#ffb4e4" if trap else "#ffdb83"
    p.save()
    if k in ("work","listen"):
        p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(gold))
        for i in range(3):p.drawEllipse(pt(b,.05+i*.065,.18+.018*math.sin(age*6+i)),2*u,2*u)
    elif k=="glasses":
        lifted_wing(p,b,.83,.52-.19*ease,24,u)
        q=pt(b,.83,.29);star(p,q.x(),q.y(),4*u,gold)
    elif k=="inspect":
        q=pt(b,.86,.40+.16*(1-ease));r=12*u
        p.setPen(QPen(QColor("#d6ad52"),2.8*u));p.setBrush(QColor(211,243,255,60))
        p.drawEllipse(q,r,r);p.drawLine(q+QPointF(r*.7,r*.7),q+QPointF(r*1.65,r*1.65))
        star(p,q.x()-r*.3,q.y()-r*.45,3*u,"#fff")
    elif k in ("sleep","concern"):
        p.setPen(QColor(gold));f=p.font();f.setBold(True);f.setPixelSize(int(13*u));p.setFont(f)
        p.drawText(pt(b,.84,.18+.02*math.sin(age*4)),"z Z" if k=="sleep" else "?")
    elif k in ("rain","fan"):
        for i in range(7):
            if k=="fan":
                bill(p,x+6*u*math.sin(i*.51),y-10*u-i*2*u,10*u,-55+i*16+6*math.sin(age*6))
            else:
                s=(t-i*.055)*1.7
                if 0<s<1:
                    bill(p,x+30*u*math.cos(i*2.1)*s,y-90*u*s+115*u*s*s,9*u,i*33+s*150)
    elif k=="phone":
        q=pt(b,.81,.57-.16*ease);p.translate(q);p.rotate(-16+6*math.sin(age*6))
        p.setPen(QPen(QColor("#fff0ff"),1.5*u));p.setBrush(QColor("#ed3b96"))
        p.drawRoundedRect(QRectF(-9*u,-24*u,18*u,24*u),3*u,3*u)
        p.drawRoundedRect(QRectF(-9*u,1*u,18*u,20*u),3*u,3*u)
        p.fillRect(QRectF(-6*u,-20*u,12*u,15*u),QColor("#3d114c"))
        for i in range(3):
            for j in range(3):star(p,(-4+j*4)*u,(5+i*4)*u,1.2*u,"#ffffff")
        star(p,9*u,-24*u,4*u,gold)
    elif k=="nails":
        q=pt(b,.76,.8);p.translate(q.x()+7*u*math.sin(age*13),q.y()-8*u)
        p.rotate(-32);p.setPen(QPen(QColor("#ffe7f9"),1*u));p.setBrush(QColor("#d73e8b"))
        p.drawRoundedRect(QRectF(-15*u,-3*u,30*u,6*u),3*u,3*u)
        star(p,13*u,-3*u,3*u,"#fff")
    elif k=="camera":
        q=pt(b,.76,.55);p.translate(q);p.setPen(QPen(QColor("#edbb58"),2*u));p.setBrush(QColor("#31152a"))
        p.drawRoundedRect(QRectF(-17*u,-11*u,34*u,25*u),4*u,4*u)
        p.setBrush(QColor("#7d4e95"));p.drawEllipse(QPointF(0,1*u),8*u,8*u)
        if abs(t-.53)<.12:star(p,0,0,(6+23*math.sin((t-.41)/.24*math.pi))*u,"#fff8d0")
    elif k=="tea":
        q=pt(b,.76,.62-.22*ease);p.translate(q)
        p.setPen(QPen(QColor("#dcac62"),1.5*u));p.setBrush(QColor("#fff2db"))
        p.drawEllipse(QRectF(5*u,-8*u,10*u,12*u));p.drawRoundedRect(QRectF(-12*u,-10*u,24*u,18*u),5*u,6*u)
        p.setBrush(QColor("#87552f"));p.drawEllipse(QRectF(-11*u,-11*u,22*u,6*u))
    elif k=="rose":
        q=pt(b,.82,.46);p.setPen(QPen(QColor("#57a96d"),2*u));p.drawLine(q,q+QPointF(-8*u,32*u))
        p.setBrush(QColor("#e52f66"));p.setPen(Qt.PenStyle.NoPen)
        for i in range(5):p.drawEllipse(q+QPointF(math.cos(i*1.26)*5*u,math.sin(i*1.26)*5*u),5*u,5*u)
    elif k=="popcorn":
        q=pt(b,.77,.64);p.translate(q);p.setPen(QPen(QColor("#dcac62"),1*u));p.setBrush(QColor("#f8edd5"))
        p.drawRoundedRect(QRectF(-12*u,-13*u,24*u,30*u),3,3)
        for i in (-7,0,7):p.fillRect(QRectF(i*u,-11*u,3*u,25*u),QColor("#b42656"))
        p.setBrush(QColor("#ffe9a6"))
        for i in range(6):p.drawEllipse(QPointF((i%3-1)*7*u,(-13-i//3*5)*u),4*u,4*u)
    elif k in ("tip","chain","hearts","cheer","applause","bow","dance","nod"):
        if k=="tip" and not trap and ease>.09:
            lifted_wing(p,b,.83,.56-.29*ease,28-12*ease,u)
        if k=="applause":
            spread=.08+.06*abs(math.sin(age*13))
            lifted_wing(p,b,.49-spread,.66,-34,u)
            lifted_wing(p,b,.49+spread,.66,35,u)
        cy=.21 if k=="tip" else (.71 if k=="chain" else .43)
        for i,xx in enumerate((.12,.86,.96)):
            q=pt(b,xx,cy+(.06 if i%2 else -.10))
            star(p,q.x(),q.y(),(3+3*abs(math.sin(age*6+i)))*u,gold)
        if k=="hearts":
            for i in range(4):
                q=pt(b,.09+i*.27,.50-.35*((t+i*.13)%1))
                path=QPainterPath();path.moveTo(q.x(),q.y()+7*u)
                path.cubicTo(q.x()-16*u,q.y()-6*u,q.x()-6*u,q.y()-12*u,q.x(),q.y()-4*u)
                path.cubicTo(q.x()+6*u,q.y()-12*u,q.x()+16*u,q.y()-6*u,q.x(),q.y()+7*u)
                p.fillPath(path,QColor("#ff67b8"))
    p.restore()

def mount_stage_controls(panel,card,outer):
    m=panel.mascot
    header=outer.itemAt(0).widget().layout()
    header.setContentsMargins(5,2,4,2);header.setSpacing(3)
    header.itemAt(0).widget().setText("Alphonse")
    panel.motion_control.hide()
    toggle=QPushButton("☰");toggle.setAccessibleName("Alphonse menu")
    toggle.setToolTip("Seated acts and settings");toggle.setFixedWidth(38)
    toggle.setStyleSheet("QPushButton::menu-indicator { width:0px } QPushButton {font-size:17px;padding:2px}")
    menu=QMenu(toggle);toggle.setMenu(menu);header.insertWidget(1,toggle)
    l=card.layout();l.setContentsMargins(6,5,6,5);l.setSpacing(4)
    # Old signal targets stay alive but do not use any of the narrow chat rail.
    storage=QWidget(card);storage.hide();panel._chair_storage=storage
    for widget in (panel.name,panel.tea,panel.tip,panel.beta,panel.beta_box,panel.greeting):
        widget.setParent(storage)
    for i in range(l.count()-1,-1,-1):
        group=l.itemAt(i).layout()
        if group and group.count()==1 and isinstance(group.itemAt(0).widget(),QPushButton):
            group.itemAt(0).widget().setParent(storage)
    panel.setMinimumWidth(240)
    panel.history.setMinimumHeight(62);panel.history.setMaximumHeight(260)
    panel.input.setMinimumHeight(64);panel.input.setMaximumHeight(104)
    panel.input.setPlaceholderText("Tell Alphonse what to create…")
    panel.input.setToolTip("Ctrl+Enter to send · Enter for a new line")
    panel.input.setStyleSheet("QPlainTextEdit {font-size:13px;padding:4px;border-radius:6px;}")
    panel.use.setText("Use note");panel.use.setMinimumWidth(0)
    panel.send.setMinimumWidth(56);panel.send.setMinimumHeight(30)
    panel.status.setWordWrap(True)
    panel.feedback.setWordWrap(True)
    # Scroll on small windows; no fixed vertical constraint on conversation controls.
    scroll=QScrollArea(panel);scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    scroll.setWidget(card);panel._chair_chat_scroll=scroll
    outer.setContentsMargins(7,5,7,5);outer.setSpacing(5)
    outer.addWidget(scroll,3);outer.setStretchFactor(m,2)
    def add(where,label,fn):
        a=where.addAction(label);a.triggered.connect(lambda checked=False:fn());return a
    def check(label,value,fn):
        a=menu.addAction(label);a.setCheckable(True);a.setChecked(value);a.toggled.connect(fn)
    def rebuild():
        menu.clear()
        check("Motion",m.motion,panel.motion_control.setChecked)
        check("Automatic seated tricks",m.choreo.auto,m.set_auto)
        add(menu,"Wardrobe and settings…",panel.open_extras)
        themes=QMenu("Understudy theme",menu);menu.addMenu(themes);panel._theme_menu=themes
        for name,label in (("art_deco","Art Deco"),("george_foreman","Trap Barbie"),("beach_day","Beach Day"),("cottagecore","Cottagecore")):
            add(themes,label,lambda n=name:choose_theme(n))
        menu.addSeparator()
        acts=COTTAGE_ACTS if m._cottage_mode else BEACH_ACTS if m._beach_mode else TRAP if m._trap_outfit else DECO
        featured=tuple(COTTAGE_ACTS) if m._cottage_mode else ("wink","bounce","swim","lemonade","sunhat","umbrella") if m._beach_mode else ("rain","tip","shades","tea") if m._trap_outfit else ("tea","tip","shades","camera")
        for k in featured:
            add(menu,acts[k],lambda k=k:m.play_action(k)).setEnabled(m.motion and not m.reaction.working)
        more=QMenu("More garden acts" if m._cottage_mode else "More beach acts" if m._beach_mode else "More seated acts",menu);menu.addMenu(more);panel._chair_more_menu=more;more.setEnabled(m.motion and not m.reaction.working)
        for k,label in acts.items():
            if label not in [a.text() for a in menu.actions()]:
                add(more,label,lambda k=k:m.play_action(k))
        build_life_menu(menu,panel)
        check("Movie clips",cinema.enabled(m),lambda on:cinema.set_enabled(m,on))
        check("Filmed automatic acts only",cinema.movies_only(m),lambda on:cinema.set_movies_only(m,on))
        movies=QMenu("Cinema clips",menu);menu.addMenu(movies)
        movies.setEnabled(m.motion and not m.reaction.working and cinema.enabled(m))
        names={**DECO,**TRAP,**BEACH_ACTS,**{k:v[0] for k,v in ACTS.items()},**COTTAGE_ACTS}
        for key in cinema.bank(m).actions(cinema.theme_of(m)):
            if key in names:add(movies,names[key],lambda k=key:m.play_action(k))
        check("Beta mode",panel.beta.isChecked(),panel.beta.setChecked)
        if panel.beta.isChecked():
            surprises=QMenu(panel.discoveries.text(),menu);menu.addMenu(surprises);panel._chair_surprise_menu=surprises;surprises.setEnabled(m.motion and not m.reaction.working)
            for i,key in enumerate(SURPRISES):
                pool=COTTAGE_AUTO if m._cottage_mode else BEACH_SECRETS if m._beach_mode else SURPRISE_ACTS[bool(m._trap_outfit)]
                act=pool[i%len(pool)]
                add(surprises,acts[act]+(" ✓" if key in panel.pet.discovered() else ""),lambda k=key:panel.perform(k))
            add(surprises,"Random secret",lambda:panel.perform("random"))
    menu.aboutToShow.connect(rebuild)
    panel.al_menu=menu
    mount_chat(panel)
