"""Interactive local notes/chat shell. No inference provider is configured here."""
import math
import time
import json
import zipfile
from PySide6.QtCore import Qt, QRectF, Signal, QTimer, QSize, QPointF
from PySide6.QtGui import QPixmap, QPainter, QCursor, QKeySequence, QShortcut, QColor, QPen
from PySide6.QtWidgets import (
    QWidget,QFrame,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,QPlainTextEdit,
    QSizePolicy,QSplitter,QApplication,QCheckBox,QDialog,QComboBox,QGridLayout
)
from .atelier_style import ASSETS
from .appearance import is_foreman
from .atelier_pet import PetState,SURPRISES,COSTUMES,publish_preferences,play_cue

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
        self.pet=PetState()
        self.motion=self.pet.flag('motion')
        self.mood="ready"
        self._started=time.monotonic()
        self._mood_started=self._started
        self._last_activity=self._started
        self._action=None
        self._action_start=0.0
        self._clips={}
        self._clip_rects={}
        self._tea_served=False
        self._surprise_attempted=False
        self._costume=None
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
        costume=self.pet.costume()
        if costume!=self._costume:self._action=None
        self._costume=costume
        self._trap_outfit=costume=="Trap Barbie" or (costume=="Theme outfit" and theme)
        asset="alphonse_stunna.png" if costume=="Stunna shades" else ("chair.png" if self._trap_outfit else "classic.png")
        self._pix=QPixmap(str(ASSETS/asset))
        self.update()
    def _load_clip(self,key):
        if key not in self._clips:
            try:
                filename="alphonse_cabaret_frames.zip" if key in SURPRISES or key in ("camera","escalade") else "alphonse_motion_v2_frames.zip"
                with zipfile.ZipFile(ASSETS/filename) as bundle:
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
        if action not in ("tea","tip","camera","escalade",*SURPRISES):raise ValueError("Unknown Alphonse action")
        if not self.motion or (action=="tip" and not self._trap_outfit):return False
        key=("trap-" if self._trap_outfit else "classic-")+action if action in ("tea","tip") else action
        if not self._load_clip(key):return False
        if not automatic:
            self._last_activity=time.monotonic()
            self._tea_served=False;self._surprise_attempted=False
            if self.mood=="sleep":self.set_mood("ready")
        self._action=key
        self._action_start=time.monotonic()
        if action in SURPRISES:
            self.pet.reveal(action)
            play_cue("surprise",self.pet.flag("sound"))
            panel=self.parentWidget()
            if hasattr(panel,"refresh_surprises"):panel.refresh_surprises()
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
        if mood not in ("ready","happy","thinking","sleep","confused"):raise ValueError("Unknown Alphonse mood")
        self.mood=mood
        self._mood_started=time.monotonic()
        if mood!="sleep":self._last_activity=self._mood_started
        if mood=="thinking":self._action=None
        self.update()
    def _advance(self):
        now=time.monotonic()
        if self.mood in ("happy","confused") and now-self._mood_started>=2.3:self.set_mood("ready")
        elif self.mood=="ready" and not self._hover and now-self._last_activity>=90:
            self._action=None;self.set_mood("sleep")
        elif self.mood=="ready" and not self._hover and not self._tea_served and not self._action and now-self._last_activity>=30:
            self._tea_served=True
            self.play_action("tea",automatic=True)
        elif (self.mood=="ready" and not self._hover and not self._action
              and not self._surprise_attempted and self.pet.flag("beta")
              and self.pet.flag("idle_surprises") and now-self._last_activity>=55):
            self._surprise_attempted=True
            self.play_action(self.pet.random_surprise(),automatic=True)
        self._action_frame(now)
        self.update()
    def enterEvent(self,event):
        self._hover=True
        if self.mood=="sleep":self.set_mood("ready")
        self._last_activity=time.monotonic()
        self._tea_served=False;self._surprise_attempted=False
        self.update();super().enterEvent(event)
    def leaveEvent(self,event):
        self._hover=False;self.update();super().leaveEvent(event)
    def _greet(self):
        self.set_mood("happy");self._tea_served=False
        if self._trap_outfit:self.play_action("tip")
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
        elif self.mood=="confused" and self.motion:tilt=-8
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
        blink=self._costume!="Stunna shades" and not action_frame and self.motion and (sleepy or (t%4.7>4.57))
        if blink:
            # Eyelids are drawn inside the existing spectacle lenses.
            coords=((.484,.332,.040,.054),(.607,.284,.036,.047)) if self._trap_outfit else ((.385,.263,.078,.046),(.649,.211,.066,.039))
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
        elif self.mood=="confused" and self.motion:
            p.drawText(QPointF(self.width()*.79,22),"?")
        elif sleepy:
            p.drawText(QPointF(self.width()*.79,22),"z Z")
        p.end()

from .atelier_free_range import build_stage_mascot, mount_stage_controls
Mascot = build_stage_mascot(Mascot)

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
        motion=QCheckBox("Motion");self.motion_control=motion;motion.setChecked(PetState().flag("motion"));motion.setToolTip("Pause or resume Alphonse's movement");row.insertWidget(1,motion)
        outer.addWidget(titlebar)
        self.mascot=Mascot(self);self.mascot.clicked.connect(self.greet);outer.addWidget(self.mascot,2)
        self.pet=self.mascot.pet;publish_preferences(self.pet)
        motion.toggled.connect(self.change_motion)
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
        self.tip.setVisible(self.mascot._trap_outfit)
        gestures.addWidget(self.tea);gestures.addWidget(self.tip)
        l.addLayout(gestures)
        options=QHBoxLayout()
        self.beta=QCheckBox("Beta mode");self.beta.setChecked(self.pet.flag("beta"));options.addWidget(self.beta)
        extras=QPushButton("Extras…");extras.clicked.connect(self.open_extras);options.addWidget(extras)
        l.addLayout(options)
        self.beta_box=QFrame();self.beta_box.setObjectName("atelierCard")
        beta_layout=QVBoxLayout(self.beta_box);beta_layout.setContentsMargins(5,5,5,5);beta_layout.setSpacing(4)
        self.discoveries=QLabel();self.discoveries.setWordWrap(True);beta_layout.addWidget(self.discoveries)
        grid=QGridLayout();grid.setSpacing(3)
        self.surprise_buttons=[]
        for i,key in enumerate(SURPRISES):
            b=QPushButton(str(i+1));b.setAccessibleName("Play surprise "+str(i+1))
            b.setToolTip("Discover Alphonse's secret performance "+str(i+1))
            b.clicked.connect(lambda checked=False,k=key:self.perform(k))
            grid.addWidget(b,0,i);self.surprise_buttons.append(b)
        bonus=QHBoxLayout();bonus.setSpacing(3)
        for label,action in (("Random","random"),("Camera","camera"),("Escalade","escalade")):
            b=QPushButton(label);b.clicked.connect(lambda checked=False,k=action:self.perform(k))
            bonus.addWidget(b);self.surprise_buttons.append(b)
        beta_layout.addLayout(grid);beta_layout.addLayout(bonus);l.addWidget(self.beta_box)
        self.beta.toggled.connect(self.change_beta)
        self.feedback=QLabel("");self.feedback.setWordWrap(True);self.feedback.setObjectName("muted");self.feedback.hide();l.addWidget(self.feedback)
        self.refresh_surprises()
        self.update_controls()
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
        mount_stage_controls(self,card,outer)
        try:
            from ..director28.ui import attach_panel
            attach_panel(self)
        except Exception as exc:
            self.status.setText("Alphonse chat unavailable: "+str(exc))
    def update_controls(self):
        on=self.pet.flag("motion")
        for b in [self.tea,self.tip,*self.surprise_buttons]:b.setEnabled(on)
        self.beta_box.setVisible(self.pet.flag("beta"))
    def refresh_surprises(self):
        seen=self.pet.discovered()
        self.discoveries.setText(f"Secret acts discovered: {len(seen)}/5")
        for i,key in enumerate(SURPRISES):
            self.surprise_buttons[i].setText(str(i+1)+(" ✓" if key in seen else ""))
    def stage_preferences(self):
        publish_preferences(self.pet)
        from .atelier_workspace import TheatreStage
        for stage in self.window.findChildren(TheatreStage):stage.refresh_preferences()
    def change_motion(self,on):
        self.pet.set_flag("motion",on);self.mascot.set_motion(on)
        self.update_controls();self.stage_preferences()
    def change_beta(self,on):
        self.pet.set_flag("beta",on);self.update_controls()
    def perform(self,key):
        if key=="random":key=self.pet.random_surprise()
        if not self.mascot.play_action(key):
            self.feedback.setText("Animation unavailable. Check Motion and installed assets.")
            self.feedback.show()
        else:self.feedback.hide()
        self.refresh_surprises()
    def notify_event(self,event):
        achievement=self.pet.mark(event)
        messages={"import":"A new cast member has arrived.",
                  "stencil":"A stencil is on stage!", "save":"That's a wrap — project saved.",
                  "undo":"Let's take that scene again.", "redo":"Back on cue!",
                  "notice":"A notice from the studio.", "lab_opened":"The next act is yours.",
                  "export_requested":"Export requested."}
        if event not in messages:return
        self.feedback.setText(("Achievement unlocked: "+achievement) if achievement else messages[event])
        self.feedback.show()
        play_cue(event,self.pet.flag("sound"))
        if not self.isVisible():return
        self.mascot.set_mood("confused" if event in ("undo","notice") else "happy")
        if event=="import":self.mascot.play_action("camera")
        if event=="stencil":
            from .atelier_workspace import TheatreStage
            for stage in self.window.findChildren(TheatreStage):
                if stage.isVisible():stage.reveal()
    def open_extras(self):
        d=QDialog(self);d.setWindowTitle("Alphonse's dressing room");d.setMinimumWidth(330)
        l=QVBoxLayout(d)
        l.addWidget(QLabel("Wardrobe"))
        costume=QComboBox();costume.addItems(list(COSTUMES));costume.setCurrentText(self.pet.costume());l.addWidget(costume)
        def dress(value):
            self.pet.set_costume(value);self.refresh()
        costume.currentTextChanged.connect(dress)
        for key,label in (("idle_surprises","Discover surprises while idle (Beta mode)"),
                          ("sound","Windows sound cues"),("cursor","Stage-border jewel cursor"),
                          ("curtains","Art Deco curtain reveals"),("lights","Animated marquee lights")):
            c=QCheckBox(label);c.setChecked(self.pet.flag(key));l.addWidget(c)
            def changed(on,k=key):
                self.pet.set_flag(k,on);self.stage_preferences()
            c.toggled.connect(changed)
        l.addWidget(QLabel("Local achievements"))
        stats=QLabel();stats.setWordWrap(True);l.addWidget(stats)
        def update_stats():
            info=[f"Imports: {self.pet.count('imports')}  •  First stencils: {self.pet.count('stencils')}  •  Saves: {self.pet.count('saves')}",
                  f"Secret acts: {len(self.pet.discovered())}/5", *self.pet.milestones()]
            stats.setText("\n".join(info))
        update_stats()
        close=QPushButton("Close");close.clicked.connect(d.accept);l.addWidget(close)
        d.exec()
    def greet(self):
        self.greeting.setText(PUNS[self._pun%len(PUNS)]);self._pun+=1
    def submit(self):
        if getattr(self,"_director28",None) is not None and self._director28.active:
            self._director28.submit()
            return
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
        self.tip.setVisible(self.mascot._trap_outfit)

def install_sidebar(window, layout, stack, header_layout):
    splitter=QSplitter(Qt.Orientation.Horizontal)
    splitter.setChildrenCollapsible(False)
    splitter.addWidget(stack)
    window.alphonse=DirectorPanel(window);splitter.addWidget(window.alphonse)
    # Director 8.0: preserve the original sidebar if the optional integration fails.
    try:
        from understudy2.director8.ui import attach
        attach(window.alphonse)
    except Exception as exc:
        window.alphonse.status.setText("Director 8.0 unavailable: "+str(exc))

    splitter.setStretchFactor(0,1);splitter.setStretchFactor(1,0)
    splitter.setSizes([1160,280])
    layout.addWidget(splitter,1)
    window._atelier_split=splitter
    def _chair_rail_initial_size():
        if splitter.isVisible() and window.alphonse.isVisible() and splitter.width()>0:
            side=min(280,max(240,splitter.width()-300))
            splitter.setSizes([max(300,splitter.width()-side),side])
    QTimer.singleShot(0,_chair_rail_initial_size)
    toggle=QPushButton("Alphonse")
    toggle.setCheckable(True);toggle.setChecked(True);toggle.setToolTip("Show or hide the Director sidebar")
    header_layout.addWidget(toggle)
    window._atelier_chat_toggle=toggle
    def changed(on):
        if on:
            window.alphonse.show()
            total=max(600,splitter.width());side=getattr(window,"_atelier_chat_width",280)
            splitter.setSizes([max(300,total-side),side])
        else:
            window._atelier_chat_width=max(240,window.alphonse.width())
            window.alphonse.hide()
    toggle.toggled.connect(changed)
    window.alphonse.close_requested.connect(lambda:toggle.setChecked(False))


# ALPHONSE_LIVE_CHAT_1
from .alphonse_live_chat import upgrade_panel as _live_upgrade, ready_after_attach as _live_ready
_live_upgrade(DirectorPanel)
_live_previous_sidebar = install_sidebar
def install_sidebar(window, layout, stack, header_layout):
    result = _live_previous_sidebar(window, layout, stack, header_layout)
    _live_ready(window.alphonse)
    return result


# ALPHONSE_GRADUATE_1
from .alphonse_graduate import upgrade_panel as _graduate_upgrade, ready as _graduate_ready
_graduate_upgrade(DirectorPanel)
_graduate_previous_sidebar = install_sidebar
def install_sidebar(window, layout, stack, header_layout):
    result = _graduate_previous_sidebar(window, layout, stack, header_layout)
    _graduate_ready(window.alphonse)
    return result
