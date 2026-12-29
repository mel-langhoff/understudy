"""Deterministic, offline mascot choreography. No Qt or model dependencies."""
from dataclasses import dataclass
import math
import random

STAND_X = .29
SEAT_X = .74
FLOOR = .92
SEAT_Y = .68
LEFT, RIGHT = .24, .49
DECO_ACTS = ("bow", "hop", "inspect", "pace", "wave")
TRAP_ACTS = ("strut", "dance", "hop", "sparkle", "wave")
ACTS = tuple(dict.fromkeys(DECO_ACTS + TRAP_ACTS + ("sit", "stand", "sleep")))
def clamp(v, lo, hi): return max(lo, min(hi, v))
def ease(t): return t*t*(3-2*t)
def lerp(a,b,t): return a+(b-a)*t

@dataclass(frozen=True)
class Pose:
    x: float = STAND_X
    y: float = FLOOR   # feet, not the center of the sprite
    lift: float = 0.0
    angle: float = 0.0
    squash: float = 1.0
    seated: bool = False
    effect: str = ""

class Choreography:
    """Continuous position, timed actions, and automatic rests.

    A chair never moves; only the character's feet are interpolated. A new
    command starts at the currently displayed pose, including an interrupted hop.
    """
    def __init__(self, now=0.0, rng=None):
        self.rng = rng or random.Random()
        self.pose = Pose()
        self.origin = self.pose
        self.action = "idle"
        self.started = now
        self.duration = 0.0
        self.next_idle = now + 4.0
        self.trap = False
        self.enabled = True
        self.autonomous = True
        self.target_x = STAND_X
        self.target_y = FLOOR

    def reset(self, now, trap=False):
        self.__init__(now, self.rng)
        self.trap = trap

    def pause(self, now):
        self.update(now, automatic=False)
        self.enabled = False
        self.pose = Pose(self.pose.x, self.pose.y, seated=self.pose.seated)
        self.origin = self.pose
        self.action = "idle"

    def resume(self, now):
        self.enabled = True
        self.next_idle = now + 3.0

    def command(self, action, now):
        if action not in ACTS: raise ValueError(action)
        if not self.enabled: return False
        self.update(now, automatic=False)
        self.origin = self.pose
        self.started = now
        self.action = action
        self.target_x = (SEAT_X if action in ("sit", "sleep") else
                         STAND_X if action == "stand" or self.pose.seated else
                         clamp(self.pose.x, LEFT, RIGHT))
        self.target_y = SEAT_Y if action in ("sit", "sleep") else FLOOR
        self.duration = {"sit":1.25, "stand":1.1,"sleep":2.2,"bow":2.4,"hop":1.34,
                         "inspect":3.4,"pace":5.0,"wave":2.0,"strut":4.0,
                         "dance":3.5,"sparkle":2.6}[action]
        return True

    def toggle_seat(self, now):
        return self.command("stand" if self.pose.seated or self.action in ("sit","sleep") else "sit", now)

    def drag(self, x, now):
        if not self.enabled: return
        self.pose = Pose(clamp(x, LEFT, RIGHT), FLOOR)
        self.origin = self.pose; self.action = "idle"; self.next_idle = now+7

    def update(self, now, automatic=True):
        if not self.enabled: return self.pose
        if self.action == "idle":
            if automatic and self.autonomous and now >= self.next_idle:
                if self.pose.seated:
                    self.command("stand", now)
                else:
                    self.command(self.rng.choice(("sit", "sit", *(TRAP_ACTS if self.trap else DECO_ACTS))), now)
            return self.pose
        elapsed = max(0.,now-self.started)
        if elapsed >= self.duration:
            seated = self.action in ("sit","sleep")
            self.pose = Pose(self.target_x,self.target_y,seated=seated,effect="sleep" if self.action=="sleep" else "")
            self.action = "idle"; self.next_idle = now + (9 if seated else 4)
            return self.pose
        t=elapsed/self.duration
        a=self.action
        if a in ("sit","stand","sleep"):
            p=ease(min(1,t*1.4 if a=="sleep" else t))
            self.pose=Pose(lerp(self.origin.x,self.target_x,p),lerp(self.origin.y,self.target_y,p),
                           lerp(self.origin.lift,0,p)+.11*math.sin(math.pi*p),lerp(self.origin.angle,0,p)+math.sin(math.pi*p)*(-7 if a=="stand" else 5),
                           1+.04*math.sin(math.pi*p),p>=1 and a!="stand",
                           "sleep" if a=="sleep" and p>=1 else "")
            return self.pose
        # Any floor act first dismounts in a short hop.
        lead=.28 if self.origin.seated or self.origin.y<FLOOR-.01 or a!="hop" else .035
        intro=min(1,t/lead)
        p=ease(intro)
        x=lerp(self.origin.x,self.target_x,p); y=lerp(self.origin.y,FLOOR,p)
        lift=lerp(self.origin.lift,0,p)+(.07*math.sin(math.pi*p) if self.origin.seated or self.origin.y<FLOOR-.01 else 0.)
        angle=lerp(self.origin.angle,0,p); squash=lerp(self.origin.squash,1,p); effect=""
        q=clamp((t-lead)/(1-lead),0,1)
        if intro>=1:
            if a in ("pace","strut"):
                # travel to the farther edge and back, ending at initial target
                far=RIGHT if self.target_x<(LEFT+RIGHT)/2 else LEFT
                x=clamp(self.target_x+(far-self.target_x)*math.sin(math.pi*q)**2,LEFT,RIGHT)
                lift=.044*abs(math.sin(q*math.pi*10)); angle=math.sin(q*math.pi*10)*(9 if a=="strut" else 5)
                effect="sparkle" if a=="strut" else "thinking"
            elif a=="hop":
                # Crouch, spring, rebound and settle on the toes.
                def bump(start,end):
                    u=clamp((q-start)/(end-start),0,1)
                    return 4*u*(1-u)
                big=bump(.13,.56)
                tiny=bump(.61,.86)
                lift=.143*big+.061*tiny
                squash=1-.094*bump(0,.15)+.038*big-.073*bump(.52,.64)-.038*bump(.84,.96)
                angle=-4*big+3*tiny+1.5*bump(.86,1)
                x=clamp(x+.027*math.sin(math.pi*q)**2,LEFT,RIGHT)
            elif a=="dance":
                x=clamp(self.target_x+.065*math.sin(2*math.pi*q)*math.sin(math.pi*q),LEFT,RIGHT)
                lift=(.13 if a=="hop" else .075)*abs(math.sin(q*math.pi*(3 if a=="hop" else 6)))
                angle=math.sin(q*math.pi*6)*(10 if a=="dance" else 6)
                squash=1-.1*max(0,math.cos(q*math.pi*6))*math.sin(math.pi*q)
                effect="sparkle" if a=="dance" else ""
            elif a=="bow": angle=22*math.sin(math.pi*q)**2; squash=1-.08*math.sin(math.pi*q)
            elif a=="inspect": angle=-12*math.sin(math.pi*q)**2; effect="inspect"
            elif a=="wave": angle=9*math.sin(q*math.pi*5)*math.sin(math.pi*q); lift=.04*math.sin(math.pi*q); effect="wave"
            elif a=="sparkle": lift=.08*math.sin(math.pi*q)**2; angle=7*math.sin(q*math.pi*4); effect="sparkle"
        self.pose=Pose(x,y,lift,angle,squash,False,effect)
        return self.pose
