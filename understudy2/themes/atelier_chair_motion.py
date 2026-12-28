"""Pure timing and choreography for a seated mascot. No UI or inference dependencies."""
from math import sin, pi
from random import Random

DECO = {
    "tea":"Tea time", "tip":"Tip beret", "shades":"Stunna shades",
    "camera":"Camera flash", "inspect":"Inspect stencil", "popcorn":"Popcorn",
    "rose":"Present a rose", "applause":"Seated ovation", "sleep":"Little nap",
    "glasses":"Adjust spectacles", "dance":"Chair shimmy",
}
TRAP = {
    "rain":"Make it rain", "tip":"Tip pimp hat", "shades":"Shutter shades",
    "tea":"Tea time", "fan":"Fan cash", "dance":"Chair dance",
    "nails":"File talons", "phone":"Diamond flip phone", "chain":"Chain sparkle",
    "hearts":"Hearts and glitter", "camera":"Paparazzi flash", "sleep":"Little nap",
}
DURATIONS = dict(tea=3.2,tip=2.2,shades=3.2,camera=2.0,inspect=1.7,popcorn=3.0,
                 rose=2.4,applause=1.7,sleep=4.,glasses=1.6,dance=2.8,rain=2.7,
                 fan=2.7,nails=3.,phone=3.,chain=2.,hearts=2.5,listen=.85,
                 nod=.85,concern=1.35,cheer=1.35,bow=1.5,work=0.,
                 wink=2.0,bounce=3.1,lemonade=4.1,swim=6.0,sunhat=4.0,umbrella=5.0)
ALIASES={"hop":"cheer","stand":"nod","toggle":"nod","sit":"nod","pace":"work",
         "strut":"dance","wave":"applause","sparkle":"hearts","celebrate":"applause",
         "escalade":"camera"}
# All clips are previously supplied, fully seated performances.
CLIPS={
    False:{"tea":"classic-tea","camera":"camera","popcorn":"surprise-1","rose":"surprise-2"},
    True: {"tea":"trap-tea","tip":"trap-tip","rain":"surprise-3","dance":"surprise-5"},
}
# Keep the legacy unlock identities while making the actual performance theme-correct.
SURPRISE_ACTS={False:("popcorn","rose","applause","shades","glasses"),
               True:("tea","fan","rain","shades","dance")}
AUTO={False:("tea","tip","glasses","inspect","popcorn","rose","sleep","shades"),
      True:("tea","tip","fan","dance","nails","phone","chain","hearts","shades")}

class SeatMotion:
    def __init__(self,now,seed=None):
        self.action="idle";self.start=now;self.duration=0.;self.auto=True
        self.enabled=True;self.working=False;self.next_idle=now+12
        self._rng=Random(seed);self.last_auto=None
    def command(self,key,now,duration=None):
        key=ALIASES.get(key,key)
        if not self.enabled or key not in DURATIONS:return False
        self.action=key;self.start=now
        self.duration=DURATIONS[key] if duration is None else max(0.,duration)
        self.next_idle=now+max(0.,self.duration)+self._rng.uniform(12,23)
        return True
    def clear(self,now):
        self.action="idle";self.start=now;self.duration=0.;self.next_idle=now+12
    def pause(self,now):
        self.enabled=False;self.clear(now)
    def resume(self,now):
        self.enabled=True;self.clear(now)
        if self.working:self.command("work",now)
    def tick(self,now,trap,automatic=True,choices=None):
        if not self.enabled:return None
        if self.action=="work" and not self.working:self.clear(now)
        elif self.action!="idle" and self.duration and now-self.start>=self.duration:
            self.clear(now)
        if self.working:
            if self.action!="work":self.command("work",now)
            return None
        if self.action=="idle" and self.auto and automatic and now>=self.next_idle:
            pool=tuple(choices) if choices else AUTO[bool(trap)]
            options=[k for k in pool if k!=self.last_auto] or list(pool)
            key=self._rng.choice(options);self.last_auto=key
            self.next_idle=now+20
            return key
        return None
    def progress(self,now):
        return max(0.,min(1.,(now-self.start)/self.duration)) if self.duration else 0.
    def pose(self,now):
        """Angle and Y scale of the bird only; the chair never moves."""
        if not self.enabled:return 0.,1.
        age=max(0.,now-self.start);t=self.progress(now);e=sin(pi*t)
        k=self.action
        if k=="work":return -2+1.5*sin(age*2.3), 1+.009*sin(age*2.8)
        if k in ("tip","bow"):return (9 if k=="tip" else 6)*e,1-.032*e
        if k=="sleep":return 6*e,1-.025*e
        if k in ("cheer","applause","dance","hearts","rain"):
            return 4*sin(age*9)*e,1+.025*sin(age*9)*e
        if k in ("listen","inspect","glasses","shades","nod","concern"):
            return (-5 if k=="concern" else 4)*e*sin(pi*t if k!="nod" else 2*pi*t),1-.017*e
        return .7*sin(now*1.9),1+.008*sin(now*2.5)
