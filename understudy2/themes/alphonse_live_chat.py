"""Local text chat, independent of the mascot and the generation workflow."""
import http.client,json,queue,threading
from PySide6.QtCore import QTimer

MODELS=("qwen2.5:3b","qwen2.5:1.5b","gemma3:4b","qwen3-vl:4b","qwen3:8b")
SYSTEM="""You are Alphonse, Understudy's friendly little art director. Address the artist warmly, concisely and practically. Help with engraving, stencil decisions, artistic direction, and using Understudy. The artist has final approval. Understudy has Studio, Director, Costume Department, Makeup, Critic, and Fourth Wall. Mage and Klein are image-editing options; don't invent controls, engine capabilities, or image results. This chat is text-only; you cannot see the project image. You cannot run tools, launch jobs, modify art, save rules, or train yourself from this chat. Never claim to have done so. Offer directions as suggestions and tell the artist to use the explicit stencil or editing controls when appropriate. A short greeting or ordinary conversation is fine."""

def request(path,payload=None,timeout=15):
    if path not in ("/api/tags","/api/chat"):raise ValueError("Unsupported local endpoint")
    c=http.client.HTTPConnection("127.0.0.1",11434,timeout=timeout)
    try:
        c.request("GET" if payload is None else "POST",path,None if payload is None else json.dumps(payload),{"Content-Type":"application/json"})
        r=c.getresponse();raw=r.read(2*1024*1024+1)
        if len(raw)>2*1024*1024:raise RuntimeError("Ollama reply too large.")
        if not 200<=r.status<300:raise RuntimeError("Ollama returned HTTP "+str(r.status)+": "+raw[:250].decode(errors="replace"))
        d=json.loads(raw)
        if not isinstance(d,dict):raise RuntimeError("Invalid Ollama response.")
        return d
    finally:c.close()

def model_for(rows):
    # Never pull models, use a remote model, or send chat through a cloud tag.
    installed={name for row in rows if isinstance(row,dict) and not row.get("remote_host") and not row.get("remote_model") for name in (row.get("name"),row.get("model")) if isinstance(name,str)}
    for name in MODELS:
        if name in installed:return name
    raise RuntimeError("No supported local chat model found. Run ollama list; no models were downloaded.")

def reply(messages,context,call=request):
    try:
        rows=call("/api/tags").get("models")
    except OSError as exc:raise RuntimeError("Can't reach local Ollama. Open Ollama or run ollama serve, then try again.") from exc
    if not isinstance(rows,list):raise RuntimeError("Invalid local model list.")
    model=model_for(rows)
    body={"model":model,"stream":False,"keep_alive":0,"options":{"num_gpu":0,"num_ctx":4096,"num_predict":384,"temperature":0.5},
          "messages":[{"role":"system","content":SYSTEM+"\nProject state: "+context}]+messages[-12:]}
    if model.startswith("qwen3:"):body["think"]=False
    try:obj=call("/api/chat",body,timeout=300)
    except (TimeoutError,OSError) as exc:raise RuntimeError("Local chat did not respond. Check Ollama and retry; no stencil job was started.") from exc
    msg=obj.get("message",{})
    text=msg.get("content") if isinstance(msg,dict) else None
    if not isinstance(text,str) or not text.strip():raise RuntimeError("Ollama returned no reply. Try another message.")
    return model,text.strip()

def project_context(panel):
    try:
        w=panel.window;s=w.current()
        if s is None or w.stack.currentIndex()!=0:return "No active Studio project."
        p=s.project
        return "Studio is open. Photograph: "+("loaded" if p.photo is not None else "not loaded")+". Stencil: "+("loaded" if p.stencil is not None else "not loaded")+". No image pixels provided."
    except Exception:return "Project state unavailable."

def mood(panel,value):
    try:panel.mascot.set_mood(value)
    except Exception:pass

def reaction(panel,event):
    try:
        from .atelier_reactions import react
        react(panel,event)
    except Exception:pass

def setup(panel):
    panel._live_busy=False;panel._live_messages=[];panel._live_queue=queue.Queue()
    panel._live_timer=QTimer(panel);panel._live_timer.setInterval(100)
    panel._live_timer.timeout.connect(lambda:poll(panel))
    panel.history.setPlaceholderText("Ask Alphonse about your art. Replies are local.")
    panel.input.setPlaceholderText("Chat with Alphonse…")
    panel.use.setToolTip("Send your last typed message to the current project's stencil direction (not the AI reply).")
    panel.status.setText("Local chat ready · text only. Send a message to connect to Ollama.")

def submit(panel):
    if panel._live_busy:return
    message=panel.input.toPlainText().strip()
    if not message:return
    if len(message)>4000:
        panel.status.setText("Keep a chat message under 4,000 characters.");return
    panel.history.appendPlainText("You · "+message+"\n")
    panel.input.clear();panel._last=message;panel.use.setEnabled(True)
    panel._live_busy=True
    panel.input.setEnabled(False);panel.send.setEnabled(False)
    panel.status.setText("Alphonse is thinking… local Ollama, CPU.")
    mood(panel,"thinking");reaction(panel,"sent")
    # Capture only textual state on GUI thread. Worker never touches widgets.
    messages=panel._live_messages+[{"role":"user","content":message}]
    # Bound request size as well as turn count.
    bounded=[];size=0
    for m in reversed(messages[-12:]):
        if size+len(m["content"])>14000:break
        bounded.insert(0,m);size+=len(m["content"])
    context=project_context(panel);out=panel._live_queue
    def work():
        try:
            model,answer=reply(bounded,context)
            out.put((model,answer,message,None))
        except Exception as exc:out.put((None,None,message,str(exc)))
    threading.Thread(target=work,daemon=True,name="Alphonse local chat").start()
    panel._live_timer.start()

def poll(panel):
    try:model,answer,message,error=panel._live_queue.get_nowait()
    except queue.Empty:return
    panel._live_timer.stop();panel._live_busy=False
    panel.input.setEnabled(True);panel.send.setEnabled(bool(panel.input.toPlainText().strip()))
    if error:
        panel.history.appendPlainText("Chat error · "+error+"\n")
        panel.status.setText(error);panel.input.setPlainText(message);mood(panel,"confused")
    else:
        panel._live_messages.extend(({"role":"user","content":message},{"role":"assistant","content":answer}))
        panel._live_messages=panel._live_messages[-12:]
        panel.history.appendPlainText("Alphonse · "+answer+"\n")
        panel.status.setText("Local chat · "+model+" · ready")
        mood(panel,"happy")
    panel.input.setFocus()

def use_note(panel,old_use):
    if not getattr(panel,"_last",""):return
    try:
        w=panel.window;s=w.current()
        if s is None or w.stack.currentIndex()!=0:
            panel.status.setText("Open a Studio project first.");return
        old_use(panel)
        # Existing Director attach receives only explicit artist direction.
        panel.message_submitted.emit(panel._last)
        if getattr(panel,"_ensemble_attached",False):panel.status.setText("Direction copied · click Direct / revise stencil or Create stencil to review.")
    except Exception as exc:panel.status.setText("Direction could not be copied: "+str(exc))

def upgrade_panel(cls):
    if getattr(cls,"_live_chat_installed",False):return
    original_init,original_use=cls.__init__,cls.use_note
    def init(self,*args,**kwargs):
        original_init(self,*args,**kwargs)
        setup(self)
    def note(self):return use_note(self,original_use)
    cls.__init__=init;cls.submit=submit;cls.use_note=note
    cls._live_chat_installed=True

def ready_after_attach(panel):
    # attach() may replace setup's label. Keep the real health status explicit.
    panel.status.setText("Local chat ready · Send to ask Alphonse. Use in stencil copies direction.")
