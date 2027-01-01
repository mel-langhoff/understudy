"""Visible, read-only browser choreography. All Playwright calls stay on the worker."""
import threading
from . import web_research as web

class Control:
    def __init__(self, cancel, speed=1.0):
        self.cancel = cancel
        self.paused = threading.Event()
        self.set_speed(speed)

    def set_speed(self, speed):
        self.speed = max(.35, min(3.0, float(speed)))

    def checkpoint(self, page=None):
        while self.paused.is_set():
            if self.cancel.is_set(): raise web.Stopped("Research stopped.")
            if page is None: self.cancel.wait(.08)
            else: page.wait_for_timeout(80)
        if self.cancel.is_set(): raise web.Stopped("Research stopped.")

    def delay(self, page, milliseconds):
        remaining = float(milliseconds)
        while remaining > 0:
            self.checkpoint(page)
            chunk = min(remaining, 60 * self.speed)
            page.wait_for_timeout(max(1, int(chunk/self.speed)))
            remaining -= chunk

# Shadow DOM isolates our decoration from page styling; no event interception.
OVERLAY = r"""() => {
  if (window.__alphonseMotionV2?.host?.isConnected) return;
  const host = document.createElement('div');
  host.style.cssText='position:fixed!important;inset:0!important;z-index:2147483647!important;pointer-events:none!important;display:block!important';
  const shadow=host.attachShadow({mode:'closed'});
  shadow.innerHTML=`<style>
    :host{pointer-events:none!important}
    #arrow,#ring,#frame,#label{position:absolute;pointer-events:none;box-sizing:border-box}
    #arrow{left:0;top:0;width:29px;height:35px;filter:drop-shadow(0 2px 3px #35114b99);}
    #ring{width:42px;height:42px;border:3px solid #ff64be;border-radius:50%;opacity:0;transform:translate(-50%,-50%);}
    #frame{border:3px solid #dc55db;border-radius:9px;box-shadow:0 0 0 4px #ef93ed55;display:none;}
    #label{left:16px;bottom:16px;background:#4b1459;color:#fff1fa;padding:9px 13px;border:1px solid #ffa7d4;border-radius:9px;font:600 13px system-ui;max-width:70%;white-space:normal;}
  </style><div id="frame"></div><div id="ring"></div><div id="arrow">
  <svg viewBox="0 0 29 35" width="29" height="35"><path d="M2 2 L2 29 L10 21 L16 33 L22 30 L16 18 L27 17 Z" fill="#8d38d1" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg>
  </div><div id="label">Alphonse is exploring</div>`;
  const arrow=shadow.querySelector('#arrow'),ring=shadow.querySelector('#ring'),frame=shadow.querySelector('#frame'),label=shadow.querySelector('#label');
  const move=(x,y)=>{arrow.style.transform='translate('+x+'px,'+y+'px)';};
  document.addEventListener('mousemove',e=>move(e.clientX,e.clientY),true);
  document.addEventListener('mousedown',e=>{
    ring.style.left=e.clientX+'px';ring.style.top=e.clientY+'px';
    ring.animate([{opacity:1,transform:'translate(-50%,-50%) scale(.35)'},{opacity:0,transform:'translate(-50%,-50%) scale(1.6)'}],{duration:550});
  },true);
  window.__alphonseMotionV2={host,move,label,frame,show(v){host.style.setProperty('visibility',v?'visible':'hidden','important');}};
  document.documentElement.appendChild(host);move(40,90);
}"""

class Motion:
    def __init__(self, page, control, emit):
        self.page, self.control, self.emit = page, control, emit
        self.x, self.y = 40, 90

    def install(self):
        self.control.checkpoint(self.page)
        self.page.evaluate(OVERLAY)

    def say(self, message):
        self.emit(message)
        self.install()
        self.page.evaluate("(s)=>{window.__alphonseMotionV2.label.textContent=s}", message)

    def clear(self):
        self.page.evaluate("()=>{const a=window.__alphonseMotionV2;if(a)a.frame.style.display='none'}")

    def move(self,x,y):
        self.install()
        ox,oy=self.x,self.y
        for i in range(1,17):
            self.control.checkpoint(self.page)
            t=i/16; t=t*t*(3-2*t)
            self.x,self.y=ox+(x-ox)*t,oy+(y-oy)*t
            self.page.mouse.move(self.x,self.y)
            self.control.delay(self.page,24)

    def scroll(self, delta):
        self.control.checkpoint(self.page)
        self.clear()
        # Incremental actual wheel input, with short event-loop yields.
        for _ in range(8):
            self.control.checkpoint(self.page)
            self.page.mouse.wheel(0, round(delta/8))
            self.control.delay(self.page,38)

    def reveal(self, loc):
        self.control.checkpoint(self.page)
        # Scroll incrementally toward the element rather than instantly jumping.
        for _ in range(8):
            box=loc.bounding_box(timeout=1500)
            if not box: return None
            height=self.page.evaluate("innerHeight")
            center=box["y"]+box["height"]/2
            if 30<=center<=height-30: break
            self.scroll(max(-900,min(900,center-height/2)))
        self.control.checkpoint(self.page)
        loc.scroll_into_view_if_needed(timeout=3000)
        self.control.delay(self.page,120)
        return loc.bounding_box(timeout=1500)

    def highlight(self,loc):
        box=self.reveal(loc)
        if not box:return
        self.install()
        self.page.evaluate("""b=>{const f=window.__alphonseMotionV2.frame;
          Object.assign(f.style,{display:'block',left:b.x+'px',top:b.y+'px',width:b.width+'px',height:b.height+'px'})}""",box)
        width,height=self.page.evaluate("()=>[innerWidth,innerHeight]")
        await_x=max(2,min(width-2,box["x"]+box["width"]/2))
        await_y=max(2,min(height-2,box["y"]+box["height"]/2))
        self.move(await_x,await_y)
        self.control.delay(self.page,650)

    def click(self,loc,expected,normalize):
        self.clear()
        box=self.reveal(loc)
        if not box:return False
        x,y=box["x"]+box["width"]/2,box["y"]+box["height"]/2
        self.move(x,y)
        self.control.checkpoint(self.page)
        # Ensure the same actual anchor is still under the cursor after scrolling
        # (no clicking overlapping buttons, forms, or other unrelated targets).
        hits=loc.evaluate("""(e,p)=>({href:e.href,hit:e.contains(document.elementFromPoint(p[0],p[1])),
            safe:!e.hasAttribute('download')&&(!e.target||e.target==='_self')})""",[x,y],timeout=1500)
        if not hits["safe"] or not hits["hit"] or normalize(hits["href"])!=expected:return False
        self.page.mouse.down()
        # Real mouse down triggers the pink pulse. Hold briefly before release.
        try:self.page.wait_for_timeout(110)
        finally:self.page.mouse.up()
        return True

    def capture(self, callback):
        self.control.checkpoint(self.page)
        self.page.evaluate("()=>window.__alphonseMotionV2?.show(false)")
        try:return callback()
        finally:
            try:self.page.evaluate("()=>window.__alphonseMotionV2?.show(true)")
            except Exception:pass
