"""Private loopback-only observer for the public research worker."""
import copy, json, os, secrets, shutil, subprocess, tempfile, threading, time, webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class Viewer:
    def __init__(self):
        self.lock=threading.RLock()
        self.cancel=None; self.server=None; self.profile=None; self.browser=None; self.command=None
        self.state={"active":False,"mode":"Idle","topic":"","provider":"","status":"Waiting for a research mission","history":[],"results":[],"page":None,"links":[],"phase":"idle","remaining":0}
    def begin(self,cancel,topic,mode,provider,budget):
        with self.lock:
            self.cancel=cancel;self.command=None
            self.state.update(active=True,mode="Auto",topic=topic,provider=provider,status="Preparing research",history=[],results=[],page=None,links=[],phase="working",remaining=budget,permission=mode)
    def snapshot(self):
        with self.lock:return copy.deepcopy(self.state)
    def event(self,line):
        with self.lock:
            self.state["status"]=str(line)[:300]
            self.state["history"]=(self.state["history"]+[{"time":time.strftime("%H:%M:%S"),"text":str(line)[:350]}])[-100:]
    def results(self,q,rows):
        with self.lock:
            self.state.update(results=[{"title":str(x["title"])[:200],"url":x["url"]} for x in rows[:24]],page=None,links=[])
        self.event("Results for: "+q)
    def page(self,p,links):
        with self.lock:
            self.state.update(page={k:p.get(k,"") for k in ("title","url","extract","kind")},links=links[:20])
        self.event("Read: "+p["title"])
    def budget(self,n):
        with self.lock:self.state["remaining"]=n
    def reviewing(self):
        with self.lock:self.state.update(phase="review",mode="Auto",remaining=0);self.command=None
    def finish(self,message):
        with self.lock:self.state.update(active=False,mode="Idle",phase="idle");self.command=None
        self.event(message)
    def submit(self,name,value=""):
        with self.lock:
            s=self.state
            if not s["active"]:return False,"No active research mission."
            if name=="stop":
                self.cancel.set();self.command=None;s["mode"]="Stopping";return True,"Stop requested."
            if self.cancel.is_set() or s["phase"]!="working":return False,"Final review is underway; Stop is still available."
            if name in ("pause","resume","takeover"):
                s["mode"]={"pause":"Paused","resume":"Auto","takeover":"Manual"}[name]
                self.command=None
                self.event({"pause":"Pause requested after current operation.","resume":"Automatic research resumed.","takeover":"Manual control requested after current operation."}[name])
                return True,"Accepted."
            if name in ("search","open") and s["mode"]=="Manual" and s["remaining"]>0:
                if self.command is not None:return False,"One action is already queued."
                if not isinstance(value,str) or not 1<=len(value.strip())<= (200 if name=="search" else 1800):return False,"Invalid input length."
                self.command={"action":name,("query" if name=="search" else "url"):value.strip(),"_manual":True}
                return True,"Queued."
            return False,"Choose Take Over first."
    def gate(self,check):
        """Worker owns all network actions; UI only queues commands."""
        while True:
            check()
            with self.lock:
                if self.state["mode"]=="Auto":return None
                if self.state["mode"]=="Manual" and self.command is not None:
                    action=self.command;self.command=None;return action
            time.sleep(.1)
    def start(self):
        if self.server:return self.url
        token=secrets.token_urlsafe(32);owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def respond(self,status,body,ctype="application/json"):
                self.send_response(status)
                self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(body)))
                self.send_header("Cache-Control","no-store");self.send_header("Referrer-Policy","no-referrer")
                self.send_header("X-Content-Type-Options","nosniff");self.send_header("X-Frame-Options","DENY")
                self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
                self.end_headers();self.wfile.write(body)
            def valid(self):
                return self.headers.get("Host")==owner.host
            def do_GET(self):
                if not self.valid():return self.respond(403,b"{}")
                if self.path=="/"+token+"/":return self.respond(200,HTML.encode(),"text/html; charset=utf-8")
                if self.path=="/"+token+"/state":return self.respond(200,json.dumps(owner.snapshot(),ensure_ascii=False).encode())
                self.respond(404,b"{}")
            def do_POST(self):
                if not self.valid() or self.headers.get("Origin")!="http://"+owner.host or self.path!="/"+token+"/command":return self.respond(403,b"{}")
                try:
                    n=int(self.headers.get("Content-Length","0"))
                    if not 0<n<=8192:raise ValueError()
                    self.connection.settimeout(3)
                    data=json.loads(self.rfile.read(n));ok,msg=owner.submit(data["action"],data.get("value",""))
                    return self.respond(200 if ok else 409,json.dumps({"message":msg}).encode())
                except (ValueError,KeyError,TypeError,OSError):return self.respond(400,b'{"message":"Invalid request."}')
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.server.daemon_threads=True
        self.host="127.0.0.1:"+str(self.server.server_port);self.url="http://"+self.host+"/"+token+"/"
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        return self.url
    def open(self):
        url=self.start()
        # Prefer an isolated Firefox profile, not the user's logged-in profile.
        if self.browser and self.browser.poll() is None:
            return url
        if self.profile:shutil.rmtree(self.profile,ignore_errors=True)
        paths=[shutil.which("firefox"),*[str(Path(os.environ.get(key,"C:/Program Files"))/"Mozilla Firefox"/"firefox.exe") for key in ("PROGRAMFILES","PROGRAMFILES(X86)")]]
        exe=next((p for p in paths if p and Path(p).is_file()),None)
        if exe:
            try:
                self.profile=tempfile.mkdtemp(prefix="alphonse-reader-")
                self.browser=subprocess.Popen([exe,"-no-remote","-profile",self.profile,"-new-window",url])
                return url
            except OSError:pass
        webbrowser.open(url,new=2);return url
    def close(self):
        if self.server:self.server.shutdown();self.server.server_close();self.server=None
        if self.browser and self.browser.poll() is None:
            try:self.browser.terminate();self.browser.wait(timeout=3)
            except (OSError,subprocess.TimeoutExpired):pass
        if self.profile and (self.browser is None or self.browser.poll() is not None):shutil.rmtree(self.profile,ignore_errors=True)

HTML=r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Alphonse | Research Observatory</title><style>
*{box-sizing:border-box}body{margin:0;background:#171019;color:#f4e9f0;font:15px system-ui, sans-serif}header{padding:24px 30px;border-bottom:1px solid #493344;display:flex;align-items:center;justify-content:space-between;gap:12px;background:#211623}h1{font:28px Georgia,serif;margin:0;color:#f2c98c}h2{font:23px Georgia,serif;margin:0 0 16px}h3{font-size:13px;text-transform:uppercase;letter-spacing:.1em;color:#d9a6c1;margin-top:25px}small,.muted{color:#c8b5c2}.toolbar{display:flex;gap:8px;flex-wrap:wrap;padding:16px 30px;border-bottom:1px solid #493344}button,input{font:inherit;border:1px solid #75516c;border-radius:6px;padding:10px 14px;background:#322135;color:#fff}button{cursor:pointer}button:hover{background:#57354c}button:disabled{opacity:.4;cursor:default}.primary{background:#a52d65;border-color:#c65c8c}.stop{color:#ffc0c6}.layout{display:grid;grid-template-columns:minmax(230px,27%) 1fr;min-height:70vh}.side{padding:22px;border-right:1px solid #493344;background:#211623}.main{padding:28px;min-width:0}.status{margin-bottom:15px;color:#f2c98c;overflow-wrap:anywhere}.log{border-left:2px solid #7a4566;padding:0 0 8px 12px;margin:0 0 10px;font-size:13px;overflow-wrap:anywhere}.log small{display:block}.results{display:grid;gap:9px}.result{text-align:left;overflow-wrap:anywhere;width:100%}.result small{display:block;margin-top:4px}.reader{background:#f9f2ec;color:#382b36;padding:24px;border-radius:10px;margin:16px 0;line-height:1.7;overflow-wrap:anywhere}.reader h2{color:#3a2736}.source{font-size:12px;color:#79515e;margin:0 0 14px}.type{display:inline-block;background:#edd6c6;color:#5a3545;border-radius:4px;padding:4px 8px;font-weight:600}.manual{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}.manual input{flex:1;min-width:180px}.pill{font-size:13px;color:#ffc7df;border:1px solid #75516c;border-radius:20px;padding:7px 12px}.notice{color:#9b788d;font-size:13px;margin-top:18px}@media(max-width:720px){.layout{grid-template-columns:1fr}.side{order:2;border:0}.main{padding:18px}header{padding:18px}.toolbar{padding:12px 18px}}
</style><header><div><h1>Alphonse · Observatory</h1><small>Live public research reader</small></div><span class="pill" id="mode">Idle</span></header>
<div class="toolbar"><button id="pause">Pause</button><button id="resume" class="primary">Resume Al</button><button id="takeover">Take over</button><button id="stop" class="stop">Stop research</button><span id="remaining" class="muted"></span></div>
<div class="layout"><aside class="side"><h2>Activity</h2><div id="history"></div></aside><main class="main"><h2 id="topic">Waiting for a research mission</h2><div id="status" class="status"></div><div id="provider" class="muted"></div><div class="manual"><input id="entry" placeholder="Public search terms or HTTPS address"><button id="search">Search</button><button id="open">Open</button></div><div id="message" class="muted" role="status"></div><section id="reader"></section><h3>Search results</h3><div id="results" class="results"></div><h3>Links on current page</h3><div id="links" class="results"></div><p class="notice">Reader view shows retrieved text, not external website scripts or a full rendered site. Takeover uses the same permissions and mission budget. Pause takes effect between operations; Stop cancels the mission.</p></main></div>
<script>
const $=id=>document.getElementById(id);let active=false,manual=false;
async function command(action,value){try{const r=await fetch('command',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,value})});$('message').textContent=(await r.json()).message;}catch(e){$('message').textContent='Viewer disconnected.'}}
for(const k of ['pause','resume','takeover','stop'])$(k).onclick=()=>command(k);
for(const k of ['search','open'])$(k).onclick=()=>command(k,$('entry').value);
function make(tag,text,cls){const x=document.createElement(tag);x.textContent=text||'';if(cls)x.className=cls;return x}
function resultRows(id,rows){const p=$(id);p.replaceChildren();for(const r of rows){const b=make('button',r.title,'result');b.append(make('small',r.url));b.disabled=!manual;b.onclick=()=>command('open',r.url);p.append(b)}if(!rows.length)p.append(make('small','No results yet.'))}
let last='';
async function update(){try{const r=await fetch('state',{cache:'no-store'});if(!r.ok)throw Error();const s=await r.json();const key=JSON.stringify(s);if(key===last)return;last=key;active=s.active;manual=active&&s.mode==='Manual'&&s.phase==='working'&&s.remaining>0;const work=active&&s.phase==='working'&&s.mode!=='Stopping';$('mode').textContent=s.mode;$('topic').textContent=s.topic||'Waiting for a research mission';$('status').textContent=s.status;$('provider').textContent=[s.provider,s.permission].filter(Boolean).join(' · ');$('remaining').textContent=s.active?s.remaining+' actions remaining':'';for(const k of ['pause','resume','takeover'])$(k).disabled=!work;$('stop').disabled=!active||s.mode==='Stopping';for(const k of ['search','open','entry'])$(k).disabled=!manual;const h=$('history');h.replaceChildren();for(const e of [...s.history].reverse()){const d=make('div',e.text,'log');d.prepend(make('small',e.time));h.append(d)}const p=$('reader');p.replaceChildren();if(s.page){const article=make('article','','reader');article.append(make('span',s.page.kind||'Retrieved page excerpt','type'),make('h2',s.page.title),make('div',s.page.url,'source'),make('div',s.page.extract));p.append(article)}resultRows('results',s.results);resultRows('links',s.links);}catch(e){$('status').textContent='Viewer disconnected. Reopen from Green Room.';for(const k of ['pause','resume','takeover','stop','search','open','entry'])$(k).disabled=true;}}
async function poll(){await update();setTimeout(poll,600)}poll();
</script></html>'''
