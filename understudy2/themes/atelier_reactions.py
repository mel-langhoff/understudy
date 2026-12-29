"""Passive UI feedback. No inference, file writes, or worker control."""
import time
from collections import OrderedDict

# Reactions are deliberately short and prioritized. Typing/candidate changes
# never displace a live worker or a confirmed completion celebration.
ACTIONS={
    "opened":("hop",1.35,2), "opening_tools":("inspect",1.1,2),
    "typing":("listen",.85,1), "sent":("nod",.85,2),
    "import":("camera",2.3,4), "selected":("nod",.75,2),
    "compare":("inspect",1.15,2), "started":("work",0,5),
    "finished":("hop",1.35,6), "failed":("concern",1.35,6),
    "cancelled":("nod",.8,6), "approved":("celebrate",1.8,7),
    "saved":("bow",1.5,5), "export_png":("bow",1.5,5),
    "export_pdf":("bow",1.5,5), "undo":("concern",1.1,3),
    "notice":("concern",1,3), "redo":("nod",.8,3),
}

class ReactionState:
    def __init__(self):
        self.event="";self.until=0.;self.priority=0
        self.working=False;self.last=OrderedDict()
    def trigger(self,event,now):
        if event not in ACTIONS:return None
        action,duration,priority=ACTIONS[event]
        if event=="started":
            self.working=True
        elif event in ("finished","failed","cancelled"):
            self.working=False
        elif self.working:
            return None
        if event not in ("started","finished","failed","cancelled","approved"):
            if now-self.last.get(event,-1000)<(.55 if event=="typing" else .22):return None
            if now<self.until and priority<self.priority:return None
        self.last[event]=now
        self.event=event;self.until=now+duration;self.priority=priority
        return action
    def clear(self):
        self.__init__()
    def local_pose(self,now):
        """Small attention/nod/concern motions evaluated without resetting clips."""
        if now>=self.until:return (0.,1.)
        from math import sin,pi
        duration=ACTIONS.get(self.event,("",1,0))[1] or 1
        t=max(0,min(1,1-(self.until-now)/duration));s=sin(pi*t)
        action=ACTIONS.get(self.event,("",0,0))[0]
        if action=="listen":return (4.5*s,1+.012*s)
        if action=="nod":return (5*sin(2*pi*t)*s,1-.018*s)
        if action=="concern":return (-6*s,1-.025*s)
        return (0.,1.)

def react(panel,event):
    """A mascot failure cannot break the real callback."""
    try:
        mascot=getattr(panel,"mascot",None)
        fn=getattr(mascot,"react",None)
        if callable(fn):fn(event)
    except Exception:
        pass

def studio_react(studio,event):
    try:
        panel=getattr(studio.window(),"alphonse",None)
        # Confirmed exports already arrive here. Capture just the exported
        # preview in memory, and only when the cosmetic feature is enabled.
        if event in ("export_png","export_pdf"):
            capture=getattr(getattr(panel,"mascot",None),"capture_stencil",None)
            if callable(capture):capture(getattr(studio,"preview",None))
        react(panel,event)
    except Exception:pass

def window_react(window,event):
    try:react(getattr(window,"alphonse",None),event)
    except Exception:pass

def mount_chat(panel):
    """Connect to real submission and typing signals without inspecting text."""
    if getattr(panel,"_bb_signals",False):return
    panel._bb_signals=True
    panel.input.textChanged.connect(lambda:react(panel,"typing") if panel.input.toPlainText().strip() else None)
    panel.message_submitted.connect(lambda _message:react(panel,"sent"))
