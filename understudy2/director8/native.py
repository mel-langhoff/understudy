"""Existing Audition graphs, transport with scoped cancellation and cache identity."""
import io,json,time,hashlib,threading,queue,uuid
from pathlib import Path
from PIL import Image
from .klein_core import Client,WebSocket,result_entry,dimensions,SAMPLER
from .mage_core import build_graph,MAGE,KLEIN,mage_dimensions

class Cancelled(Exception):pass

def hash_bytes(x):return hashlib.sha256(x).hexdigest()
def png(im):
    b=io.BytesIO();im.convert("RGB").save(b,format="PNG");return b.getvalue()
def check(cancel):
    if cancel():raise Cancelled("Cancelled at safe boundary.")

def choose_size(im,edge,engine=KLEIN):
    # Reproduce exact per-engine sizing from the successful standalone Audition.
    return (mage_dimensions if engine==MAGE else dimensions)(im.width,im.height,edge)
def graph_identity(g,comfy,schema):
    """Stat fingerprint, not cryptographic verification of installed weights."""
    rows=[]
    for node in g.values():
        inputs=node["inputs"]
        for key,folder in (("unet_name","diffusion_models"),("clip_name","text_encoders"),("vae_name","vae")):
            if key not in inputs:continue
            root=(comfy/"models"/folder).resolve();p=(root/inputs[key]).resolve()
            if not p.is_relative_to(root) or not p.is_file():return None
            st=p.stat();rows.append([key,str(p),st.st_size,st.st_mtime_ns,st.st_ctime_ns])
    if len(rows)!=3:return None
    clean=json.loads(json.dumps(g));clean["4"]["inputs"]["image"]="REFERENCE";clean["16"]["inputs"]["filename_prefix"]="OUTPUT"
    return hash_bytes(json.dumps([rows,clean,schema.get("TextEncodeMageFlowEdit"),schema.get("UNETLoader"),schema.get("CLIPLoader")],sort_keys=True).encode())

class Native:
    def __init__(self,comfy,port=8188,client=None):
        self.comfy=Path(comfy);self.client=client or Client(port);self.port=port
        self.schema=self.client.json("/object_info",timeout=45)
    def available(self,engine):
        try:build_graph(engine,"doctor.png","stencil",640,640,42,"doctor",self.schema);return True
        except (ValueError,RuntimeError,KeyError,TypeError):return False
    def visual_available(self,engine):
        try:
            from .visual_graph import extend_graph
            g=build_graph(engine,"doctor.png","doctor",640,640,42,"doctor",self.schema)
            extend_graph(g,engine,"swatch.png",self.schema)
            return True
        except (ValueError,RuntimeError,KeyError,TypeError):return False
    def idle(self):
        q=self.client.json("/queue")
        if not all(isinstance(q.get(k),list) for k in ("queue_running","queue_pending")):raise RuntimeError("Invalid ComfyUI queue")
        if q["queue_running"] or q["queue_pending"]:raise RuntimeError("ComfyUI has other work; wait before submitting.")
    def run(self,engine,image,prompt,seed,edge,out,cancel,emit,cache=None,*,style_reference=None):
        check(cancel);self.idle()
        w,h=choose_size(image,edge,engine)
        working=image.resize((w,h),Image.Resampling.LANCZOS)
        data=png(working)
        g=build_graph(engine,"doctor.png",prompt,w,h,seed,"director8/test",self.schema)
        if style_reference is not None:
            from .visual_graph import extend_graph
            g=extend_graph(g,engine,"swatch.png",self.schema)
        ident=graph_identity(g,self.comfy,self.schema) if style_reference is None else None
        key=hash_bytes((ident+hash_bytes(data)).encode()) if ident else None
        dest=Path(out);dest.mkdir(parents=True,exist_ok=False);path=dest/"raw.png"
        (dest/"working.png").write_bytes(data)
        if style_reference is not None:(dest/"style-swatch.png").write_bytes(style_reference)
        if cache and key:
            c=Path(cache)/key
            try:
                raw=(c/"image.png").read_bytes()
                if hash_bytes(raw)==(c/"sha256").read_text().strip():
                    with Image.open(io.BytesIO(raw)) as im:im.verify()
                    path.write_bytes(raw);return path,{"cached":True,"identity":ident,"width":w,"height":h,"workflow":g}
            except (OSError,ValueError):pass
        upload=self.client.upload(data);check(cancel);self.idle()
        g=build_graph(engine,upload,prompt,w,h,seed,"director8/"+uuid.uuid4().hex,self.schema)
        if style_reference is not None:
            check(cancel);self.idle()
            swatch_upload=self.client.upload(style_reference);check(cancel);self.idle()
            g=extend_graph(g,engine,swatch_upload,self.schema)
        (dest/"graph.json").write_text(json.dumps(g,indent=2),encoding="utf8")
        ws=None;events=queue.Queue()
        try:
            if isinstance(self.client,Client):
                try:
                    ws=WebSocket(self.port,self.client.id)
                    def listen():
                        try:
                            for m in ws.messages():events.put(m)
                        except Exception:pass
                    threading.Thread(target=listen,daemon=True).start()
                except Exception:ws=None
            check(cancel)
            try:pid=self.client.submit(g)
            except Exception as exc:raise RuntimeError("Submission response uncertain; inspect ComfyUI queue before retrying.") from exc
            (dest/"submission.json").write_text(json.dumps({"prompt_id":pid}),encoding="utf8")
            sent=False;missing=0;failures=0
            while True:
                while not events.empty():
                    m=events.get();d=m.get("data",{})
                    if d.get("prompt_id")==pid and m.get("type")=="progress" and str(d.get("node",SAMPLER))==SAMPLER:
                        emit("sampling",f"{engine}: step {d.get('value')}/{d.get('max')}",d.get("value",0),d.get("max",4))
                if cancel() and not sent:
                    emit("cancel",self.client.cancel(pid),0,0);sent=True
                try:hist=self.client.history(pid);failures=0
                except Exception:
                    failures+=1
                    if failures>=5:raise RuntimeError("Lost connection to submitted job "+pid+"; inspect queue.")
                    time.sleep(1);continue
                if hist:
                    try:entry=result_entry(hist)
                    except RuntimeError as exc:
                        if sent:raise Cancelled("Server ended cancelled job.") from exc
                        raise
                    if entry:
                        raw=self.client.image(entry)
                        with Image.open(io.BytesIO(raw)) as im:im.verify()
                        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):raise ValueError("Expected PNG")
                        path.write_bytes(raw)
                        if cache and key:
                            c=Path(cache)/key;c.mkdir(parents=True,exist_ok=True)
                            tmp=c/(uuid.uuid4().hex+".tmp");tmp.write_bytes(raw);tmp.replace(c/"image.png")
                            (c/"sha256").write_text(hash_bytes(raw))
                        if sent:raise Cancelled("Result saved from completed job; cancellation requested.")
                        return path,{"prompt_id":pid,"cached":False,"identity":ident,"width":w,"height":h,"workflow":g}
                q=self.client.json("/queue")
                present=any(x[1]==pid for k in ("queue_running","queue_pending") for x in q.get(k,[]))
                missing=0 if present or hist else missing+1
                if missing>=5:
                    if sent:raise Cancelled("Cancelled job absent from queue.")
                    raise RuntimeError("Submitted job disappeared; inspect history.")
                time.sleep(.35)
        finally:
            if ws:ws.close()
