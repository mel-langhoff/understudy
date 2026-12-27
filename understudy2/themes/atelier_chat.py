"""Interactive local notes/chat shell. No inference provider is configured here."""
import math
import time
import json
import zipfile
from PySide6.QtCore import Qt, QRectF, Signal, QTimer, QSize, QPointF
from PySide6.QtGui import QPixmap, QPainter, QCursor, QKeySequence, QShortcut, QColor, QPen
from PySide6.QtWidgets import (
    QWidget,QFrame,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,QPlainTextEdit,
    QSizePolicy,QSplitter,QApplication,QCheckBox
)
from .atelier_style import ASSETS
from .appearance import is_foreman

PUNS=("Places, darling! The stencil is the star.",
      "Break a leg, not your engraving bit.",
      "The show must glow!",
      "I'm a director, not a drama llama.",
      "That's a wrap, sweetheart!",
      "Let's give those lines a standing ovation!")

class Mascot(QWidget):
    clicked=Signal()
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName("atelierTransparent")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip("Click Alphonse for a theatrical hello")
        self.setAccessibleName("Alphonse mascot — theatrical hello")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred)
        self.setMinimumHeight(118)
        self.setMaximumHeight(315)
        self._hover=False
        self._pulse=False
        self.motion=True
        self.mood="ready"
        self._started=time.monotonic()
        self._mood_started=self._started
        self._last_activity=self._started
        self._action=None
        self._action_start=0.0
        self._clips={}
        self._clip_rects={}
        self._tea_served=False
        self._foreman=is_foreman()
        self.timer=QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._advance)
        self._pix=QPixmap()
        self.refresh()
    def sizeHint(self): return QSize(320,265)
    def refresh(self):
        theme=is_foreman()
        if theme!=self._foreman:self._action=None
        self._foreman=theme
        self._pix=QPixmap(str(ASSETS/("chair.png" if theme else "classic.png")))
        self.update()
    def _load_clip(self,key):
        if key not in self._clips:
            try:
                with zipfile.ZipFile(ASSETS/"alphonse_motion_v2_frames.zip") as bundle:
                    spec=json.loads(bundle.read("manifest.json"))[key]
                    frames=[]
                    self._clip_rects[key]=QRectF(*spec["bounds"])
                    for name,ms in spec["frames"]:
                        pix=QPixmap()
                        if not pix.loadFromData(bundle.read(name)):raise ValueError("Invalid animation frame")
                        frames.append((pix,max(.04,ms/1000)))
                    if not frames:raise ValueError("Empty animation")
                    self._clips[key]=frames
            except (OSError,ValueError,KeyError,zipfile.BadZipFile):
                self._clips[key]=[]
        return self._clips[key]
    def play_action(self,action,automatic=False):
        if action not in ("tea","tip"):raise ValueError("Unknown Alphonse action")
        if not self.motion or (action=="tip" and not self._foreman):return False
        key=("trap-" if self._foreman else "classic-")+action
        if not self._load_clip(key):return False
        if not automatic:
            self._last_activity=time.monotonic()
            self._tea_served=False
            if self.mood=="sleep":self.set_mood("ready")
        self._action=key
        self._action_start=time.monotonic()
        self.update()
        return True
    def _action_frame(self,now):
        if not self._action or not self.motion:return None
        frames=self._clips.get(self._action,[])
        remaining=now-self._action_start
        total=sum(duration for _,duration in frames)
        if remaining>=total or not frames:
            self._action=None
            return None
        # A short fade reduces the jump from the original illustration.
        opacity=min(1.0,max(0.0,remaining/.12),max(0.0,(total-remaining)/.12))
        for pix,duration in frames:
            if remaining<duration:return pix,opacity,self._clip_rects[self._action]
            remaining-=duration
        return None
    def set_motion(self,on):
        self.motion=bool(on)
        if self.motion and self.isVisible():
            self._started=time.monotonic()
            self.timer.start()
        else:self.timer.stop();self._action=None
        self.update()
    def showEvent(self,event):
        super().showEvent(event)
        if self.motion:self.timer.start()
    def hideEvent(self,event):
        self.timer.stop()
        self._action=None
        super().hideEvent(event)
    def set_mood(self,mood):
        if mood not in ("ready","happy","thinking","sleep"):raise ValueError("Unknown Alphonse mood")
        self.mood=mood
        self._mood_started=time.monotonic()
        if mood!="sleep":self._last_activity=self._mood_started
        if mood=="thinking":self._action=None
        self.update()
    def _advance(self):
        now=time.monotonic()
        if self.mood=="happy" and now-self._mood_started>=2.3:self.set_mood("ready")
        elif self.mood=="ready" and not self._hover and now-self._last_activity>=90:
            self._action=None;self.set_mood("sleep")
        elif self.mood=="ready" and not self._hover and not self._tea_served and not self._action and now-self._last_activity>=30:
            self._tea_served=True
            self.play_action("tea",automatic=True)
        self._action_frame(now)
        self.update()
    def enterEvent(self,event):
        self._hover=True
        if self.mood=="sleep":self.set_mood("ready")
        self._last_activity=time.monotonic()
        self._tea_served=False
        self.update();super().enterEvent(event)
    def leaveEvent(self,event):
        self._hover=False;self.update();super().leaveEvent(event)
    def _greet(self):
        self.set_mood("happy");self._tea_served=False
        if self._foreman:self.play_action("tip")
        self._pulse=True;self.update();QTimer.singleShot(180,self._end_pulse);self.clicked.emit()
    def _end_pulse(self):
        self._pulse=False;self.update()
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self._greet()
        super().mouseReleaseEvent(event)
    def keyPressEvent(self,event):
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter,Qt.Key.Key_Space):
            self._greet();event.accept();return
        super().keyPressEvent(event)
    def paintEvent(self,event):
        if self._pix.isNull():return
        p=QPainter(self);p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
        if not is_foreman():
            # Art Deco proscenium: simple stepped metallic geometry behind the character.
            p.setPen(QPen(QColor("#79623B"),1))
            for i in range(3):
                off=8+i*7
                p.drawRect(QRectF(off,off,self.width()-2*off,self.height()-2*off))
            p.setPen(QPen(QColor("#514226"),1))
            for i in range(-4,5):
                p.drawLine(self.width()//2, self.height()-12, int(self.width()/2+i*self.width()/9), 13)
        now=time.monotonic()
        t=now-self._started if self.motion else 0.0
        age=now-self._mood_started
        happy=self.motion and self.mood=="happy"
        thinking=self.motion and self.mood=="thinking"
        sleepy=self.motion and self.mood=="sleep"
        # Reserve room for movement without resizing or disturbing the layout.
        scale=min((self.width()-20)/self._pix.width(),(self.height()-22)/self._pix.height())
        scale*=.92 if self._pulse and self.motion else (.98 if self._hover else .95)
        if scale<=0:return
        bob=0 if not self.motion else math.sin(t*2.2)*2.5
        tilt=0 if not self.motion else math.sin(t*1.4)*1.7
        if happy:
            bob-=abs(math.sin(age*8))*7*max(0,1-age/2.3)
            tilt+=math.sin(age*8)*3
        elif thinking:tilt=-6+math.sin(t*3)*3
        elif sleepy:tilt=7;bob=math.sin(t*1.2)*1.4
        w=self._pix.width();h=self._pix.height()
        p.save()
        p.translate(self.width()/2,self.height()/2+bob)
        p.rotate(tilt)
        p.scale(scale,scale)
        p.translate(-w/2,-h/2)
        action_frame=self._action_frame(now)
        if action_frame:
            frame,opacity,source_rect=action_frame
            fscale=min(w/source_rect.width(),h/source_rect.height())
            fw=source_rect.width()*fscale;fh=source_rect.height()*fscale
            p.setOpacity(1-opacity)
            p.drawPixmap(QRectF(0,0,w,h),self._pix,QRectF(self._pix.rect()))
            p.setOpacity(opacity)
            p.drawPixmap(QRectF((w-fw)/2,(h-fh)/2,fw,fh),frame,source_rect)
            p.setOpacity(1)
        else:
            p.drawPixmap(QRectF(0,0,w,h),self._pix,QRectF(self._pix.rect()))
        blink=not action_frame and self.motion and (sleepy or (t%4.7>4.57))
        if blink:
            # Eyelids are drawn inside the existing spectacle lenses.
            coords=((.484,.332,.040,.054),(.607,.284,.036,.047)) if is_foreman() else ((.385,.263,.078,.046),(.649,.211,.066,.039))
            for cx,cy,rx,ry in coords:
                cx*=w;cy*=h;rx*=w;ry*=h
                p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor("#302039"))
                p.drawEllipse(QPointF(cx,cy),rx,ry)
                pen=QPen(QColor("#b587ba"));pen.setWidthF(max(1,w/190));p.setPen(pen)
                p.drawArc(QRectF(cx-rx*.82,cy-ry*.12,rx*1.64,ry*.64),180*16,180*16)
        p.restore()
        p.setPen(QPen(QColor("#ffb9e7" if is_foreman() else "#ffd681"),2))
        if happy:
            for i,(x,y) in enumerate(((.13,.2),(.87,.17),(.88,.73))):
                r=4+2*math.sin(age*8+i)
                x*=self.width();y*=self.height()
                p.drawLine(QPointF(x-r,y),QPointF(x+r,y))
                p.drawLine(QPointF(x,y-r),QPointF(x,y+r))
        elif thinking:
            for i in range(3):
                p.drawEllipse(QPointF(14+i*11,22+3*math.sin(t*6+i)),2.5,2.5)
        elif sleepy:
            p.drawText(QPointF(self.width()*.79,22),"z Z")
        p.end()

class DirectorPanel(QFrame):
    message_submitted=Signal(str)  # Future Director controller may connect explicitly.
    close_requested=Signal()
    def __init__(self,window):
        super().__init__(window)
        self.window=window
        self.setObjectName("atelierRail")
        self.setMinimumWidth(240)
        self._last=""
        self._pun=0
        outer=QVBoxLayout(self);outer.setContentsMargins(9,9,9,9);outer.setSpacing(7)
        titlebar=QFrame();titlebar.setObjectName("atelierCard")
        row=QHBoxLayout(titlebar);row.setContentsMargins(9,4,5,4)
        title=QLabel("The Director");title.setObjectName("heading");row.addWidget(title,1)
        hide=QPushButton("Hide");hide.setToolTip("Hide Alphonse's sidebar");hide.clicked.connect(self.close_requested.emit);row.addWidget(hide)
        motion=QCheckBox("Motion");motion.setChecked(True);motion.setToolTip("Pause or resume Alphonse's movement");row.insertWidget(1,motion)
        outer.addWidget(titlebar)
        self.mascot=Mascot(self);self.mascot.clicked.connect(self.greet);outer.addWidget(self.mascot,2)
        motion.toggled.connect(self.mascot.set_motion)
        card=QFrame();card.setObjectName("atelierCard")
        l=QVBoxLayout(card);l.setContentsMargins(9,7,9,7);l.setSpacing(6)
        self.name=QLabel("Alphonse");self.name.setObjectName("atelierTitle");self.name.setAlignment(Qt.AlignmentFlag.AlignCenter);l.addWidget(self.name)
        gestures=QHBoxLayout()
        self.tea=QPushButton("Tea time")
        self.tea.setToolTip("Watch Alphonse take a sip of tea")
        self.tea.clicked.connect(lambda:self.mascot.play_action("tea"))
        self.tip=QPushButton("Tip hat")
        self.tip.setToolTip("Alphonse salutes you in Trap Barbie")
        self.tip.clicked.connect(lambda:self.mascot.play_action("tip"))
        self.tip.setVisible(is_foreman())
        gestures.addWidget(self.tea);gestures.addWidget(self.tip)
        l.addLayout(gestures)
        motion.toggled.connect(self.tea.setEnabled)
        motion.toggled.connect(self.tip.setEnabled)
        self.greeting=QLabel("Places, darling! What shall we create today?")
        self.greeting.setWordWrap(True);self.greeting.setAlignment(Qt.AlignmentFlag.AlignCenter);l.addWidget(self.greeting)
        self.status=QLabel("Notes mode · AI chat not connected")
        self.status.setWordWrap(True);self.status.setObjectName("muted");l.addWidget(self.status)
        self.history=QPlainTextEdit();self.history.setReadOnly(True);self.history.setPlaceholderText("Your conversation notes appear here.")
        self.history.setMinimumHeight(75);self.history.setAccessibleName("Conversation history");l.addWidget(self.history,1)
        self.input=QPlainTextEdit();self.input.setPlaceholderText("Ask Alphonse or write artistic direction…")
        self.input.setAccessibleName("Message to Alphonse")
        self.input.setMinimumHeight(58);self.input.setMaximumHeight(94);l.addWidget(self.input)
        action=QHBoxLayout()
        self.use=QPushButton("Use in stencil");self.use.setEnabled(False);self.use.setToolTip("Copy your latest note into the next Stencil Lab prompt for this project")
        self.use.clicked.connect(self.use_note);action.addWidget(self.use,1)
        self.send=QPushButton("Send");self.send.setObjectName("primary");self.send.setEnabled(False);self.send.clicked.connect(self.submit);action.addWidget(self.send)
        l.addLayout(action)
        self.input.textChanged.connect(lambda:self.send.setEnabled(bool(self.input.toPlainText().strip())))
        self.shortcut=QShortcut(QKeySequence("Ctrl+Return"),self.input)
        self.shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut);self.shortcut.activated.connect(self.submit)
        outer.addWidget(card,3)
    def greet(self):
        self.greeting.setText(PUNS[self._pun%len(PUNS)]);self._pun+=1
    def submit(self):
        message=self.input.toPlainText().strip()
        if not message:return
        self.history.appendPlainText("You  ·  "+message+"\n")
        self.input.clear();self._last=message;self.use.setEnabled(True)
        self.status.setText("Saved in this session. AI chat is not connected yet.")
        self.mascot.set_mood("happy")
        self.mascot._tea_served=False
        self.message_submitted.emit(message)
    def use_note(self):
        s=self.window.current()
        if s is None or self.window.stack.currentIndex()!=0:
            self.status.setText("Open a Studio project first.");return
        s._atelier_note=self._last
        self.status.setText("Copied to this project's next Stencil Lab instructions.")
    def refresh(self):
        self.mascot.refresh()
        self.tip.setVisible(is_foreman())

def install_sidebar(window, layout, stack, header_layout):
    splitter=QSplitter(Qt.Orientation.Horizontal)
    splitter.setChildrenCollapsible(False)
    splitter.addWidget(stack)
    window.alphonse=DirectorPanel(window);splitter.addWidget(window.alphonse)
    splitter.setStretchFactor(0,1);splitter.setStretchFactor(1,0)
    splitter.setSizes([1120,320])
    layout.addWidget(splitter,1)
    window._atelier_split=splitter
    toggle=QPushButton("Alphonse")
    toggle.setCheckable(True);toggle.setChecked(True);toggle.setToolTip("Show or hide the Director sidebar")
    header_layout.addWidget(toggle)
    window._atelier_chat_toggle=toggle
    def changed(on):
        if on:
            window.alphonse.show()
            total=max(600,splitter.width());side=getattr(window,"_atelier_chat_width",320)
            splitter.setSizes([max(300,total-side),side])
        else:
            window._atelier_chat_width=max(240,window.alphonse.width())
            window.alphonse.hide()
    toggle.toggled.connect(changed)
    window.alphonse.close_requested.connect(lambda:toggle.setChecked(False))
