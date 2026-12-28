"""Opt-in menu, passive app-local activity, and user-opened scrapbook."""
import time
from PySide6.QtCore import QObject,QEvent,Qt
from PySide6.QtWidgets import (QApplication,QMenu,QDialog,QVBoxLayout,QHBoxLayout,QLabel,
    QPushButton,QScrollArea,QWidget,QCheckBox,QMessageBox)
from .atelier_life import ACTS,THEMED,COMMON,SOCIAL,ACADEMY,TRAVEL,SEASONAL,PREFS,FAVORITES

class ActivityWatch(QObject):
    """Only observes types of ordinary input events within this app.
    Does not inspect key values, text, positions, images, or other programs."""
    EVENTS=(QEvent.Type.MouseButtonPress,QEvent.Type.MouseMove,QEvent.Type.KeyPress,QEvent.Type.Wheel,QEvent.Type.TouchBegin)
    def __init__(self,mascot):
        super().__init__(mascot);self.m=mascot
        app=QApplication.instance()
        if app:app.installEventFilter(self)
    def eventFilter(self,obj,event):
        if event.type() in self.EVENTS and self.m.isVisible():
            self.m._life.note_activity(time.monotonic())
        return False

def theme_key(m):
    return "cottage" if getattr(m,"_cottage_mode",False) else "beach" if m._beach_mode else "trap" if m._trap_outfit else "deco"

def build_life_menu(menu,panel):
    m=panel.mascot;life=m._life
    root=QMenu("Alphonse’s little life",menu);menu.addMenu(root)
    def fn(where,label,cb,enabled=True):
        a=where.addAction(label);a.triggered.connect(lambda checked=False:cb());a.setEnabled(enabled);return a
    def submenu(label,keys):
        sub=QMenu(label,root);root.addMenu(sub)
        sub.setEnabled(m.motion and not m.reaction.working)
        seen=set(life.seen())
        for k in keys:
            fn(sub,ACTS[k][0]+(" ✓" if k in seen else ""),lambda k=k:m.play_action(k))
    submenu("Little habits",COMMON+("life_offended","life_wake"))
    submenu({"cottage":"Cottage garden hobbies","deco":"Art Deco hobbies","trap":"Trap Barbie hobbies","beach":"Beach Day hobbies"}[theme_key(m)],THEMED[theme_key(m)])
    submenu("Dot, dates & friends",SOCIAL)
    submenu("Art school & studio",ACADEMY+("life_export",))
    submenu("Passport & world tour",("life_passport",)+TRAVEL)
    submenu("Seasonal costumes",SEASONAL)
    root.addSeparator()
    fn(root,"Open his scrapbook…",lambda:open_scrapbook(panel))
    favorites=QMenu("Mark favorite engraving styles",root);root.addMenu(favorites)
    selected=set(life.favorites())
    for style in FAVORITES:
        a=favorites.addAction(style);a.setCheckable(True);a.setChecked(style in selected)
        a.toggled.connect(lambda on,k=style:life.favorite(k,on))
    prefs=QMenu("Personality preferences",root);root.addMenu(prefs)
    names={"extra_auto":"Automatic little-life acts","seasonal":"Seasonal surprises",
           "dot":"Automatic Dot visits","naps":"Idle naps","artist":"Automatic artist reactions",
           "gestures":"Double-click kisses & five-tap sass","scrapbook":"Remember discoveries and exports",
           "social":"Automatic friends & dates","travel":"Automatic world tours"}
    for key,label in names.items():
        a=prefs.addAction(label);a.setCheckable(True);a.setChecked(life.flag(key))
        a.toggled.connect(lambda on,k=key:life.set_flag(k,on))

def open_scrapbook(panel):
    # Only appears after a deliberate menu click; no popup notifications.
    if getattr(panel,"_life_scrapbook",None) is not None:
        panel._life_scrapbook.raise_();panel._life_scrapbook.activateWindow();return
    m=panel.mascot;life=m._life
    d=QDialog(panel);d.setWindowTitle("Alphonse’s scrapbook");d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    d.resize(560,630);panel._life_scrapbook=d
    d.destroyed.connect(lambda *_:setattr(panel,"_life_scrapbook",None))
    layout=QVBoxLayout(d)
    title=QLabel("Alphonse’s scrapbook");title.setObjectName("atelierTitle");layout.addWidget(title)
    scroll=QScrollArea(d);scroll.setWidgetResizable(True);layout.addWidget(scroll,1)
    paper=QWidget();scroll.setWidget(paper);rows=QVBoxLayout(paper)
    summary=QLabel();summary.setWordWrap(True);rows.addWidget(summary)
    passport=QLabel();passport.setObjectName("heading");passport.setWordWrap(True);rows.addWidget(passport)
    discoveries=QLabel();discoveries.setWordWrap(True);rows.addWidget(discoveries)
    badges=QLabel();badges.setWordWrap(True);rows.addWidget(badges)
    rows.addStretch(1)
    def refresh():
        seen=set(life.seen());visits=life.visits();exports=life.integer("exports")
        completed=panel.pet.count("stencils")
        trophies=[]
        if "life_dot" in seen:trophies.append("Dot’s best friend")
        if "life_graduate" in seen:trophies.append("Art school graduate (mascot costume)")
        if all(visits.values()):trophies.append("Globetrotter")
        if "life_date" in seen:trophies.append("Little heartbreaker")
        if exports:trophies.append("Curtain caller")
        if len(seen)>=15:trophies.append("Renaissance raven")
        if len(seen)==len(ACTS):trophies.append("Full cabaret")
        summary.setText(f"Little-life acts discovered: {len(seen)} / {len(ACTS)}\n"
                        f"Confirmed PNG/PDF exports recorded: {exports}\n"
                        f"Existing stencil counter: {completed}\n"
                        f"Existing project saves: {panel.pet.count('saves')}\n"
                        f"Marked favorite styles: {', '.join(life.favorites()) or 'None yet'}")
        passport.setText("Passport stamps (fictional travels)\n"+"\n".join(
            ("✓ " if count else "○ ")+ACTS[k][0]+(f" · {count} visits" if count else "") for k,count in visits.items()))
        badges.setText("Personal achievements\n"+("\n".join(trophies) if trophies else "Discover an act to begin."))
        discoveries.setText("Discovered acts\n"+("\n".join("• "+ACTS[k][0] for k in ACTS if k in seen) or "His adventures are just beginning."))
    refresh()
    footer=QHBoxLayout();layout.addLayout(footer)
    reload=QPushButton("Refresh");reload.clicked.connect(refresh);footer.addWidget(reload)
    reset=QPushButton("Reset scrapbook");footer.addWidget(reset)
    def clear():
        if QMessageBox.question(d,"Reset scrapbook?","Clear only the little-life discoveries, passport stamps and export count?")==QMessageBox.StandardButton.Yes:
            life.reset();refresh()
    reset.clicked.connect(clear)
    close=QPushButton("Close");close.clicked.connect(d.close);footer.addWidget(close)
    d.show()
