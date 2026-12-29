"""Local, non-AI mascot preferences and event bookkeeping."""
from __future__ import annotations
from random import choice

SURPRISES=tuple(f"surprise-{i}" for i in range(1,6))
DEFAULTS={"motion":True,"beta":False,"idle_surprises":True,"roam":False,
          "sound":False,"cursor":False,"curtains":True,"lights":True}
COSTUMES=("Theme outfit","Art Deco","Trap Barbie","Stunna shades")
COUNTERS=("imports","stencils","saves")
EVENTS={"import":"imports","stencil":"stencils","save":"saves"}
MILESTONES={
    "imports":{1:"Opening act",10:"Photograph collector",50:"Casting director"},
    "stencils":{1:"First stencil on stage",10:"Ten curtain calls",50:"Headliner"},
    "saves":{1:"First project saved",10:"Ten successful saves",100:"Century of saves"},
}

def settings():
    from PySide6.QtCore import QSettings
    return QSettings("Understudy","AlphonseCabaret")

class PetState:
    def __init__(self,store=None):
        self.store=settings() if store is None else store
    def flag(self,key):
        if key == "roam":return False  # BB3 stays seated
        return self.store.value("preferences/"+key,DEFAULTS[key],type=bool)
    def set_flag(self,key,on):
        if key not in DEFAULTS:raise ValueError(key)
        self.store.setValue("preferences/"+key,bool(on));self.store.sync()
    def costume(self):
        v=self.store.value("preferences/costume",COSTUMES[0],type=str)
        return v if v in COSTUMES else COSTUMES[0]
    def set_costume(self,value):
        if value not in COSTUMES:raise ValueError(value)
        self.store.setValue("preferences/costume",value);self.store.sync()
    def count(self,key):
        if key not in COUNTERS:raise ValueError(key)
        try:return max(0,self.store.value("counts/"+key,0,type=int))
        except (ValueError,TypeError):return 0
    def mark(self,event):
        if event not in EVENTS:return None
        key=EVENTS[event];n=self.count(key)+1
        self.store.setValue("counts/"+key,n);self.store.sync()
        return MILESTONES[key].get(n)
    def reveal(self,key):
        if key not in SURPRISES:raise ValueError(key)
        self.store.setValue("surprises/"+key,True);self.store.sync()
    def discovered(self):
        return tuple(k for k in SURPRISES if self.store.value("surprises/"+k,False,type=bool))
    def random_surprise(self):
        unseen=[k for k in SURPRISES if k not in self.discovered()]
        return choice(unseen or list(SURPRISES))
    def milestones(self):
        return [name for key in COUNTERS for n,name in MILESTONES[key].items() if self.count(key)>=n]
    def reset_stats(self):
        self.store.remove("counts");self.store.remove("surprises");self.store.sync()

def publish_preferences(state):
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance()
    if app:
        for key in DEFAULTS:app.setProperty("alphonse_"+key,state.flag(key))

def play_cue(event,enabled):
    """Optional existing Windows sound-scheme cues, no media downloads."""
    if not enabled:return
    try:
        import winsound
        alias={"import":"SystemAsterisk","stencil":"SystemExclamation","save":"SystemAsterisk",
               "notice":"SystemExclamation","surprise":"SystemAsterisk"}.get(event)
        if alias:winsound.PlaySound(alias,winsound.SND_ALIAS|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
    except (ImportError,RuntimeError,OSError):pass

def notify(studio,event):
    """Mascot presentation must never interrupt editing or inference."""
    try:
        panel=getattr(studio.window(),"alphonse",None)
        if panel is not None:
            panel.notify_event(event)
            from .atelier_reactions import react
            mapped={"import":"import","save":"saved","undo":"undo","redo":"redo","notice":"notice","stencil":"selected"}
            if event in mapped:react(panel,mapped[event])
    except Exception:pass

def install_observers(studio):
    """Instance-scoped observers of confirmed state changes; never intercept dialogs."""
    if getattr(studio,"_cabaret_observers",False):return
    if not all(callable(getattr(studio,key,None)) for key in ("import_file","save","undo","redo","message")):return
    studio._cabaret_observers=True
    original_import=studio.import_file
    def observed_import(key,path):
        before=getattr(studio.project,key,None)
        result=original_import(key,path)
        after=getattr(studio.project,key,None)
        if after is not None and after is not before:notify(studio,"import")
        return result
    studio.import_file=observed_import
    original_save=studio.save
    def observed_save(*args,**kwargs):
        result=original_save(*args,**kwargs)
        if result is True:notify(studio,"save")
        return result
    studio.save=observed_save
    for name,event in (("undo","undo"),("redo","redo")):
        old=getattr(studio,name)
        def observed(*args,_old=old,_event=event,**kwargs):
            before=studio.project.stencil
            result=_old(*args,**kwargs)
            if studio.project.stencil is not before:notify(studio,_event)
            return result
        setattr(studio,name,observed)
    # The app's generic message method can be an error OR an informational
    # notice. Never claim a generation failed just because a message appeared.
    old_message=studio.message
    def observed_message(*args,**kwargs):
        notify(studio,"notice")
        return old_message(*args,**kwargs)
    studio.message=observed_message
