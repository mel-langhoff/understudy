"""A separate chair and movable, theme-aware Alphonse for the Cabaret sidebar."""
from pathlib import Path
import math
import time
import json
from PySide6.QtCore import Qt,QRectF,QPointF,QSize
from PySide6.QtWidgets import QMenu
from PySide6.QtGui import QPainterPath,QPixmap,QPainter,QColor,QPen
from PySide6.QtWidgets import (QWidget,QHBoxLayout,QGridLayout,QPushButton,
    QCheckBox,QScrollArea,QSizePolicy,QApplication)
from .atelier_stage_motion import Choreography, STAND_X, SEAT_X, FLOOR, SEAT_Y

ASSET = Path(__file__).resolve().parent/"atelier_assets"
SHEET = ASSET/"alphonse_free_range.png"
BOUNDS = ASSET/"alphonse_free_range.json"

def build_stage_mascot(Base):
    """Extend existing Mascot rather than replacing its clips or preferences."""
    class FreeRangeMascot(Base):
        def __init__(self,parent=None):
            super().__init__(parent)
            self.choreo=Choreography(time.monotonic())
            self._sheet=QPixmap()
            self._sources={}
            self._dragging=False
            self._press_pos=None
            self._bird_rect=QRectF()
            self._chair_rect=QRectF()
            self._entry_done=False
            self._cash=self._heart=-100.0
            self._lean=0.0
            self.setMouseTracking(True)
            self._next_worker_check=0.0
            self._busy_seen=False
            self._sheet=QPixmap(str(SHEET))
            try:
                meta=json.loads(BOUNDS.read_text(encoding="utf-8"))
                self._sources={k:QRectF(*v) for k,v in meta.items()}
            except (OSError,ValueError,TypeError):self._sources={}
            self._seated_sheet=QPixmap(str(ASSET/"alphonse_seated.png"))
            try:
                self._seated_sources={k:QRectF(*v) for k,v in json.loads((ASSET/"alphonse_seated.json").read_text(encoding="utf-8")).items()}
            except (OSError,ValueError,TypeError):self._seated_sources={}
            self.setMinimumHeight(210)
            self.setMaximumHeight(520)
            self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
            self.setToolTip("Click Alphonse to greet him, drag him to hop around, or click his chair to sit or stand.")
            self.setAccessibleName("Alphonse's independent stage and director chair")
            self.choreo.trap=self._trap_outfit
            self.choreo.autonomous=self.pet.store.value("free_range/auto",True,type=bool)
            if not self.motion:self.choreo.pause(time.monotonic())
        def sizeHint(self):return QSize(475,440)
        def minimumSizeHint(self):return QSize(235,210)
        def refresh(self):
            super().refresh()
            if hasattr(self,"choreo"):
                self.choreo.trap=self._trap_outfit
            self.update()
        def set_auto(self,on):
            self.pet.store.setValue("free_range/auto",bool(on));self.pet.store.sync()
            self.choreo.autonomous=bool(on)
            self.choreo.next_idle=time.monotonic()+3
        def stage_action(self,action):
            if not self.motion:return False
            self._action=None
            self._last_activity=time.monotonic()
            if self.mood=="sleep":super().set_mood("ready")
            result=self.choreo.toggle_seat(self._last_activity) if action=="toggle" else self.choreo.command(action,self._last_activity)
            self.update();return result
        def set_motion(self,on):
            super().set_motion(on)
            if not on:self._cash=self._heart=-100.0
            if on:self.choreo.resume(time.monotonic())
            else:self.choreo.pause(time.monotonic())
        def showEvent(self,event):
            super().showEvent(event)
            if self.motion:self.choreo.resume(time.monotonic())
            if self.motion and not self._entry_done:
                self._entry_done=True
                self.choreo.command("wave",time.monotonic())
        def hideEvent(self,event):
            self.choreo.pause(time.monotonic());self._dragging=False;self._press_pos=None
            super().hideEvent(event)
        def set_mood(self,mood):
            before=getattr(self,"mood",None)
            super().set_mood(mood)
            if not self.motion or not hasattr(self,"choreo") or mood==before:return
            mapping={"happy":"hop","thinking":"pace","sleep":"sleep","confused":"inspect"}
            if mood in mapping and (mood!="sleep" or self.choreo.autonomous):
                self.choreo.command(mapping[mood],time.monotonic())
        def _observe_workshop(self,now):
            # Observe only the real Director 8.x Workshop UI. No model calls,
            # subprocess control, or changes to the worker or its results.
            if now<self._next_worker_check:return
            self._next_worker_check=now+.5
            dialog=QApplication.activeModalWidget()
            while dialog is not None:
                cls=type(dialog)
                if cls.__module__=="understudy2.director8.ui" and cls.__name__=="Workshop" and getattr(dialog,"panel",None) is self.parentWidget():break
                dialog=dialog.parentWidget()
            try:
                busy=bool(dialog is not None and dialog.busy())
                report=getattr(dialog,"report",None)
                if busy:
                    if not self._busy_seen:self.set_mood("thinking")
                    elif self.choreo.action=="idle":self.choreo.command("pace",now)
                elif self._busy_seen:
                    # Completion means a saved candidate for manual review,
                    # not proof of stencil quality or artist approval.
                    complete=isinstance(report,dict) and report.get("status")=="complete_manual_review" and bool(report.get("candidates"))
                    self.set_mood("happy" if complete else "ready")
                self._busy_seen=busy
            except (RuntimeError,AttributeError,TypeError):self._busy_seen=False
        def _advance(self):
            super()._advance()
            if not self.motion:return
            now=time.monotonic()
            self._observe_workshop(now)
            self._lean+=.17*(getattr(self,"_aim",0)*int(self._hover)-self._lean)
            self.choreo.update(now,automatic=not self._action and not self._hover and not self._dragging and self.mood=="ready")
            self.update()
        def enterEvent(self,event):
            super().enterEvent(event)
        def make_rain(self):
            if self.motion and self._trap_outfit and self._costume!="Stunna shades":
                self.stage_action("hop")
                self._cash=time.monotonic()+(.48 if self.choreo.pose.seated else .22)
        def _greet(self):
            # Retain greeting/notes callback, but don't immediately cover a moving
            # mascot with an old seated clip; Hat Tip remains a dedicated action.
            self.set_mood("happy")
            if self._trap_outfit:self.make_rain()
            else:
                self.stage_action("hop")
                self._heart=time.monotonic()
            self.clicked.emit()
        def _usable_sheet(self):
            return not self._sheet.isNull() and all(k in self._sources for k in ("deco_bird","trap_bird","deco_chair","trap_chair"))
        def mousePressEvent(self,event):
            if event.button()==Qt.MouseButton.LeftButton:
                self._press_pos=event.position()
                self._dragging=False
                event.accept();return
            super().mousePressEvent(event)
        def mouseMoveEvent(self,event):
            self._aim=4*(event.position().x()/max(1,self.width())-.5)
            if self.motion and self._press_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
                if self._dragging or ((event.position()-self._press_pos).manhattanLength()>8 and self._bird_rect.contains(self._press_pos)):
                    self._dragging=True
                    self._action=None
                    self.choreo.drag(event.position().x()/max(1,self.width()),time.monotonic())
                    self._last_activity=time.monotonic();self.update();event.accept();return
            super().mouseMoveEvent(event)
        def mouseReleaseEvent(self,event):
            if event.button()==Qt.MouseButton.LeftButton:
                dragging=self._dragging
                self._dragging=False;self._press_pos=None
                if not dragging:
                    if self._chair_rect.contains(event.position()) and not self._bird_rect.contains(event.position()):
                        self.stage_action("toggle")
                    else:self._greet()
                event.accept();return
            super().mouseReleaseEvent(event)
        def paintEvent(self,event):
            # Stunna shades is an existing standalone costume; preserve it
            # instead of pretending a separate matching chair sprite exists.
            if not self._usable_sheet() or self._costume=="Stunna shades":
                return super().paintEvent(event)
            now=time.monotonic()
            p=QPainter(self)
            p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
            w,h=self.width(),self.height()
            if w<10 or h<10:p.end();return
            trap=self._trap_outfit
            gold=QColor("#ffb5e1" if trap else "#d5ae65")
            # A miniature stage, with a fixed floor and subtle theme geometry.
            p.setPen(QPen(gold,1))
            for off in (4,9):
                p.drawRoundedRect(QRectF(off,off,w-2*off,h-2*off),5,5)
            p.setPen(QPen(QColor("#9b527d" if trap else "#6c5135"),1))
            p.drawLine(QPointF(12,h*FLOOR),QPointF(w-12,h*FLOOR))
            prefix="trap" if trap else "deco"
            bird=self._sources[prefix+"_bird"];chair=self._sources[prefix+"_chair"]
            pose=self.choreo.pose
            # Fixed chair always occupies the same coordinates. Art can be
            # independently scaled; normalize the seat height to the path.
            ch=min(h*.43,w*.38*chair.height()/chair.width())
            cw=ch*chair.width()/chair.height()
            self._chair_rect=QRectF(w*SEAT_X-cw/2,h*FLOOR-ch,cw,ch)
            # Align feet with the visual seat (roughly 55% down its sprite).
            seat=self._chair_rect.top()+ch*.56
            feet=pose.y*h + (FLOOR-pose.y)/(FLOOR-SEAT_Y)*(seat-SEAT_Y*h)
            # During the final landing use a distinct tucked-leg sitting pose,
            # still drawn independently over the fixed chair.
            sitter=pose.seated or (pose.y<SEAT_Y+.025 and pose.lift<.045)
            atlas=self._sheet
            if sitter and not self._seated_sheet.isNull() and prefix in self._seated_sources:
                bird=self._seated_sources[prefix];atlas=self._seated_sheet
                feet+=ch*.11
            # Preserve full hat and feet; limit height on narrow rails.
            bh=min(h*.72,w*.60*bird.height()/bird.width())
            sit_fraction=max(0,min(1,(FLOOR-pose.y)/(FLOOR-SEAT_Y)))
            max_seated_width=(2*(1-SEAT_X)*w-18)
            bh=min(bh, (w*.60*(1-sit_fraction)+max_seated_width*sit_fraction)*bird.height()/bird.width())
            # Fit mascot above chair if seated, avoiding top clipping.
            bh=min(bh, max(30,feet-h*pose.lift-12))
            bw=bh*bird.width()/bird.height()
            x=max(bw/2+8,min(w-bw/2-8,pose.x*w))
            if pose.seated or self.choreo.action in ("sit","sleep"):
                # Seat center is constrained by the chair, not by the bird bounds.
                x=lerp_clamped(x,self._chair_rect.center().x(),sit_fraction)
            x=max(bw/2+8,min(w-bw/2-8,x))
            bob=(1.4*math.sin(now*2.3) if self.motion and self.choreo.action=="idle" and not pose.seated else 0)
            foot=max(bh+10,feet-h*pose.lift+bob)
            self._bird_rect=QRectF(x-bw/2,foot-bh,bw,bh)
            frame=self._action_frame(now)
            if frame:
                # All already-owned clips have scene-specific backgrounds/
                # props. Play them intact as a temporary stage performance.
                pix,opacity,src=frame
                dest=fit(src,QRectF(10,10,w-20,h-20))
                p.drawPixmap(dest,pix,src)
                self._bird_rect=dest;self._chair_rect=QRectF()
                p.end();return
            p.drawPixmap(self._chair_rect,self._sheet,chair)
            if not sitter:
                p.save()
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(22,5,20,80))
                p.drawEllipse(QPointF(x,h*FLOOR),bw*(.29-pose.lift),bh*.022)
                p.restore()
            p.save()
            p.translate(x,foot)
            p.rotate(pose.angle+(self._lean if self.motion else 0))
            if self.motion and self.choreo.action=="idle":
                breath=.009*math.sin(now*2.45)
                p.scale(1-breath*.38,1+breath)
            p.scale(1+(1-pose.squash)*.45,pose.squash)
            p.drawPixmap(QRectF(-bw/2,-bh,bw,bh),atlas,bird)
            p.restore()
            if self.motion:
                if trap:shower(p,now-self._cash,x+bw*.39,foot-bh*.38,w,h,True)
                else:shower(p,now-self._heart,x+bw*.34,foot-bh*.72,w,h,False)
            effect=pose.effect
            if self.motion and effect:
                p.setPen(QPen(gold,2))
                ex=max(19,min(w-25,x+bw*.43));ey=max(24,foot-bh*.8)
                if effect=="sleep": p.drawText(QPointF(ex,ey),"z Z")
                elif effect=="thinking":
                    for i in range(3):p.drawEllipse(QPointF(18+i*11,22+3*math.sin(now*5+i)),2,2)
                elif effect=="inspect":
                    p.drawEllipse(QPointF(ex,ey+22),12,12);p.drawLine(QPointF(ex+9,ey+31),QPointF(ex+19,ey+41))
                else:
                    for i,(dx,dy) in enumerate(((-22,-5),(10,17),(16,-17))):
                        cx=ex+dx;cy=ey+dy;rr=3+2*math.sin(now*8+i)
                        p.drawLine(QPointF(cx-rr,cy),QPointF(cx+rr,cy));p.drawLine(QPointF(cx,cy-rr),QPointF(cx,cy+rr))
            p.end()
    return FreeRangeMascot

def lerp_clamped(a,b,t):
    t=max(0,min(1,t));return a+(b-a)*t

def fit(src,box):
    factor=min(box.width()/src.width(),box.height()/src.height())
    w=src.width()*factor;h=src.height()*factor
    return QRectF(box.center().x()-w/2,box.center().y()-h/2,w,h)

def shower(p,age,x,y,w,h,cash):
    if age<0 or age>2:return
    for i in range(12 if cash else 4):
        t=(age-.045*i)/(1.4 if cash else 1.1)
        if not 0<t<1:continue
        f=((i*7)%13)/12
        dx=((.23+.55*f)*(1 if x<w*.72 else -1) if cash else (f-.4)*.48)*w*t
        dy=h*((1.79*t*t-(1.23+.47*f)*t) if cash else -.22*t)
        p.save()
        p.translate(max(15,min(w-15,x+dx+7*math.sin(8*t+i))),max(15,y+dy))
        p.setOpacity(min(1,t*12,(1-t)*5))
        p.rotate((i%2*2-1)*(18+210*t) if cash else 12*math.sin(i+t*4))
        if cash:
            p.scale(1,.45+.55*abs(math.cos(9*t+i)))
            p.setPen(QPen(QColor("#276751"),1))
            p.setBrush(QColor("#b8f2ba"))
            p.drawRoundedRect(QRectF(-15,-8,30,16),2,2)
            p.drawRect(QRectF(-12,-6,24,12))
            p.setBrush(QColor("#479867"))
            p.drawEllipse(QPointF(0,0),5,6)
            p.setPen(QColor("#ffffff"))
            font=p.font();font.setPixelSize(10);font.setBold(True);p.setFont(font)
            p.drawText(QRectF(-8,-8,16,16),Qt.AlignmentFlag.AlignCenter,"$")
        else:
            shape=QPainterPath();shape.moveTo(0,7)
            shape.cubicTo(-17,-4,-6,-12,0,-5)
            shape.cubicTo(6,-12,17,-4,0,7)
            p.fillPath(shape,QColor("#ff829c" if i%2 else "#ffd583"))
        p.restore()

def mount_stage_controls(panel,card,outer):
    m=panel.mascot
    header=outer.itemAt(0).widget().layout()
    header.itemAt(0).widget().setText("Alphonse")
    panel.motion_control.hide()
    toggle=QPushButton("☰");toggle.setAccessibleName("Alphonse menu")
    toggle.setToolTip("Animations and settings")
    toggle.setStyleSheet("QPushButton::menu-indicator { width:0px } QPushButton {font-size:18px;padding:2px 10px}")
    menu=QMenu(toggle);toggle.setMenu(menu);header.insertWidget(1,toggle)
    # Keep original controls alive for their callbacks, but out of the chat layout.
    l=card.layout()
    storage=QWidget(card);storage.hide()
    for widget in (panel.name,panel.tea,panel.tip,panel.beta,panel.beta_box,panel.greeting):
        widget.setParent(storage)
    for i in range(l.count()-1,-1,-1):
        group=l.itemAt(i).layout()
        if group and group.count()==1 and isinstance(group.itemAt(0).widget(),QPushButton):
            group.itemAt(0).widget().setParent(storage)
    panel.history.setMinimumHeight(54);panel.history.setMaximumHeight(112)
    panel.input.setMinimumHeight(90);panel.input.setMaximumHeight(138)
    panel.input.setPlaceholderText("Tell Alphonse what to create…")
    panel.input.setToolTip("Ctrl+Enter to send · Enter for a new line")
    panel.input.setStyleSheet("QPlainTextEdit {font-size:15px;padding:7px;border:1px solid #c59568;border-radius:8px;}")
    l.setStretchFactor(panel.input,2)
    panel.send.setMinimumHeight(33)
    panel.send.setMinimumWidth(80)
    m.setMinimumHeight(145);m.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
    outer.addWidget(card,5);outer.setStretchFactor(m,7)
    def add(where,label,fn):
        a=where.addAction(label)
        a.triggered.connect(lambda checked=False:fn())
        return a
    def check(label,value,fn):
        a=menu.addAction(label);a.setCheckable(True);a.setChecked(value);a.toggled.connect(fn)
    def rebuild():
        menu.clear()
        check("Motion",m.motion,panel.motion_control.setChecked)
        check("Roam",m.choreo.autonomous,m.set_auto)
        add(menu,"Wardrobe and settings…",panel.open_extras)
        menu.addSeparator()
        if m._trap_outfit and m._costume!="Stunna shades":
            add(menu,"Make it rain",m.make_rain).setEnabled(m.motion)
        for label,key in (("Hop","hop"),("Sit / stand","toggle")):
            add(menu,label,lambda k=key:m.stage_action(k)).setEnabled(m.motion and m._costume!="Stunna shades")
        acts=menu.addMenu("More tricks");acts.setEnabled(m.motion)
        for k in ("tea","tip","camera","escalade"):
            if k!="tip" or m._trap_outfit:add(acts,"Tea time" if k=="tea" else k.title(),lambda k=k:m.play_action(k))
        if m._costume!="Stunna shades":
            for key in ("bow","wave","dance","strut","inspect","pace","sparkle","sleep"):
                add(acts,key.title(),lambda k=key:m.stage_action(k))
        check("Beta mode",panel.beta.isChecked(),panel.beta.setChecked)
        if panel.beta.isChecked():
            surprises=menu.addMenu(panel.discoveries.text());surprises.setEnabled(m.motion)
            for b in panel.surprise_buttons[:6]:add(surprises,b.text(),b.click)
    menu.aboutToShow.connect(rebuild)
    panel.al_menu=menu
    panel.status.setMaximumHeight(48)
    m.setToolTip("Click for a celebration or drag Alphonse. Click the chair to sit.")
