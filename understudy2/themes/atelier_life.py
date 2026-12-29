"""Alphonse's local life. No Qt, inference, network, chat or filesystem access."""
from datetime import date
from random import Random

# action -> (display label, duration in seconds)
ACTS = {
    "life_yawn":("Big little yawn",2.8), "life_sneeze":("Tiny sneeze",1.6),
    "life_ruffle":("Ruffle his feathers",2.5), "life_glasses":("Polish his glasses",2.8),
    "life_nap":("Take a nap",5.0), "life_wake":("Wake up, darling",1.8),
    "life_messy":("Artist's messy hair",3.4), "life_kiss":("Blow a kiss",2.4),
    "life_offended":("Dramatically offended",2.8), "life_cake":("Celebrate with cake",4.0),
    "life_book":("Read an art book",4.0), "life_bonsai":("Trim his bonsai",4.0),
    "life_espresso":("Sip espresso",3.4), "life_paint":("Paint a miniature",4.5),
    "life_conduct":("Conduct an orchestra",3.8), "life_cash":("Count his cash",3.8),
    "life_flip":("Rhinestone flip phone",3.6), "life_chain":("Polish the gold chain",3.6),
    "life_mirror":("Check his mirror",3.4), "life_fan":("Fan himself with money",3.5),
    "life_castle":("Build a sandcastle",4.2), "life_sunscreen":("Apply sunscreen",3.6),
    "life_shell":("Collect a seashell",3.8), "life_crab":("Get chased by a crab",4.5),
    "life_float":("Relax with a flamingo float",4.5),
    "life_dot":("Play with Dot the ladybug",4.6),
    "life_baby":("Meet the baby raven",4.6), "life_date":("Raven date night",4.8),
    "life_loveletter":("Send a love letter",3.5), "life_gift":("Wrap a little gift",3.5),
    "life_graduate":("Show off his diploma",4.5), "life_study":("Study art theory",4.0),
    "life_loupe":("Inspect with a jeweler's loupe",3.2), "life_dremel":("Hold his tiny rotary tool",3.8),
    "life_sketch":("Sketch in his notebook",3.8),
    "life_export":("Present the finished stencil",3.6),
    "life_ovation":("Little seated ovation",3.0),
    "life_passport":("Pack his suitcase",3.8),
    "life_paris":("Paris, France",5.0), "life_tokyo":("Tokyo, Japan",5.0),
    "life_cairo":("Cairo, Egypt",5.0), "life_venice":("Venice, Italy",5.0),
    "life_halloween":("Vampire Alphonse",4.5), "life_christmas":("Holiday Alphonse",4.5),
    "life_valentine":("Be my Valentine",4.5), "life_newyear":("New Year's sparkle",4.5),
}
# Film-backed cottage hobbies. Added alongside existing scrapbook keys.
ACTS.update({
    "life_cottage_garden":("Water the flowers",3.2),
    "life_cottage_tea":("Cottage tea time",3.2),
    "life_cottage_knit":("Knit a lavender scarf",3.2),
    "life_cottage_bake":("Bake berry tarts",3.2),
    "life_cottage_bunny":("Feed the little bunny",3.2),
    "life_cottage_forage":("Gather woodland mushrooms",3.2),
})
TRAVEL=("life_paris","life_tokyo","life_cairo","life_venice")
THEMED={
    "cottage":tuple(k for k in ACTS if k.startswith("life_cottage_")),
    "deco":("life_book","life_bonsai","life_espresso","life_paint","life_conduct"),
    "trap":("life_cash","life_flip","life_chain","life_mirror","life_fan"),
    "beach":("life_castle","life_sunscreen","life_shell","life_crab","life_float"),
}
COMMON=("life_yawn","life_sneeze","life_ruffle","life_glasses","life_nap","life_messy","life_kiss","life_cake")
SOCIAL=("life_dot","life_baby","life_date","life_loveletter","life_gift")
ACADEMY=("life_graduate","life_study","life_loupe","life_dremel","life_sketch","life_ovation")
HOLIDAY={(10,31):"life_halloween",(12,24):"life_christmas",(12,25):"life_christmas",
         (2,14):"life_valentine",(12,31):"life_newyear",(1,1):"life_newyear"}
SEASONAL=("life_halloween","life_christmas","life_valentine","life_newyear")
PREFS={"extra_auto":True,"seasonal":True,"dot":True,"naps":True,"artist":True,
       "gestures":True,"scrapbook":True,"social":True,"travel":True}
FAVORITES=("Art Nouveau","Icon","Classic engraving","Fine engraving","Stippling","Woodcut / linocut","Art Deco","Noir","Fine contour")
PREFIX="life_v1/"
class LifeState:
    """Separate cosmetic preferences and intentionally tiny, local stats."""
    def __init__(self,store,now,today=None,seed=None):
        self.store=store;self.rng=Random(seed);self.start=now;self.activity=now
        self.sleeping=False;self.waking=False;self.clicks=[];self.auto_count=0
        self.last_messy=0;self.next_extra=now+32
        self.today=today or date.today
        self.first_date=self.store.value(PREFIX+"first_day","",type=str)
        if not self.first_date:
            self.first_date=self.today().isoformat()
            self.store.setValue(PREFIX+"first_day",self.first_date);self.store.sync()
    def flag(self,key):
        return self.store.value(PREFIX+"prefs/"+key,PREFS[key],type=bool)
    def set_flag(self,key,on):
        if key not in PREFS:raise ValueError(key)
        self.store.setValue(PREFIX+"prefs/"+key,bool(on));self.store.sync()
        if key in ("naps","extra_auto") and not on:self.sleeping=self.waking=False
    def is_allowed(self,key,theme):
        if key not in ACTS:return True
        for t,keys in THEMED.items():
            if key in keys and t!=theme:return False
        return True
    def automatic_allowed(self,key):
        if key=="life_dot":return self.flag("dot")
        if key in SOCIAL:return self.flag("social")
        if key in TRAVEL or key=="life_passport":return self.flag("travel")
        if key in ACADEMY:return self.flag("artist")
        if key=="life_nap":return self.flag("naps")
        return True
    def note_activity(self,now):
        if now-self.activity>=300:self.start=now;self.last_messy=0
        self.activity=now
        if self.sleeping:self.sleeping=False;self.waking=True
    def tap(self,now):
        self.note_activity(now)
        self.clicks=[t for t in self.clicks if now-t<3.0]+[now]
        if self.flag("gestures") and len(self.clicks)>=5:
            self.clicks=[];return "life_offended"
        return None
    def integer(self,key):
        try:return max(0,self.store.value(PREFIX+key,0,type=int))
        except (TypeError,ValueError):return 0
    def seen(self):return tuple(k for k in ACTS if self.store.value(PREFIX+"seen/"+k,False,type=bool))
    def visits(self):return {k:self.integer("visits/"+k) for k in TRAVEL}
    def remember(self,key):
        if not self.flag("scrapbook") or key not in ACTS:return
        changed=not self.store.value(PREFIX+"seen/"+key,False,type=bool)
        if changed:self.store.setValue(PREFIX+"seen/"+key,True)
        if key in TRAVEL:
            self.store.setValue(PREFIX+"visits/"+key,self.integer("visits/"+key)+1);changed=True
        if changed:self.store.sync()
    def export(self):
        if self.flag("scrapbook"):
            self.store.setValue(PREFIX+"exports",self.integer("exports")+1);self.store.sync()
    def favorites(self):
        return tuple(k for k in FAVORITES if self.store.value(PREFIX+"favorites/"+k,False,type=bool))
    def favorite(self,key,on):
        if key not in FAVORITES:raise ValueError(key)
        self.store.setValue(PREFIX+"favorites/"+key,bool(on));self.store.sync()
    def reset(self):
        self.store.remove(PREFIX+"seen");self.store.remove(PREFIX+"visits");self.store.remove(PREFIX+"exports");self.store.sync()
    def seasonal(self):
        if not self.flag("seasonal"):return None
        day=self.today();tag=day.isoformat()
        if self.store.value(PREFIX+"holiday_seen","",type=str)==tag:return None
        key=HOLIDAY.get((day.month,day.day))
        try:first=date.fromisoformat(self.first_date)
        except ValueError:first=day
        # First installation anniversary of this add-on, not a guessed app birthday.
        if not key and day.year>first.year and (day.month,day.day)==(first.month,first.day):key="life_cake"
        return key
    def mark_seasonal(self):
        self.store.setValue(PREFIX+"holiday_seen",self.today().isoformat());self.store.sync()
    def special(self,now,theme,quiet,allowed=None):
        """A due extra act. Call only when the existing controller is idle."""
        if not self.flag("extra_auto"):return None
        allowed=allowed or (lambda key:True)
        if self.waking:
            self.waking=False
            if self.flag("naps") and allowed("life_wake"):return "life_wake"
        if quiet>=100 and self.flag("naps") and allowed("life_nap"):
            if not self.sleeping:
                self.sleeping=True
                return "life_nap"
            return None
        if self.sleeping:return None
        if quiet<4 or now<self.next_extra:return None
        self.next_extra=now+self.rng.uniform(29.,53.)
        seasonal=self.seasonal()
        if seasonal and allowed(seasonal):self.mark_seasonal();return seasonal
        level=int((now-self.start)//(45*60))
        if level>self.last_messy and allowed("life_messy"):
            self.last_messy=level
            return "life_messy"
        pool=list(THEMED[theme])+list(COMMON[:5])+list(SOCIAL)+list(ACADEMY[:2])+["life_passport"]
        # Trips are occasional rather than constantly replacing the stage.
        if self.rng.random()<.30:pool+=list(TRAVEL)
        pool=[k for k in pool if self.automatic_allowed(k) and allowed(k)]
        return self.rng.choice(pool) if pool else None
