"""Process-local Stencil Lab adapter. Never modifies installed Backstage source."""
import json, sys, uuid, threading, time, socket, base64, os, struct, hashlib
from pathlib import Path

def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(".tmp");tmp.write_text(json.dumps(v,indent=2),encoding="utf8");tmp.replace(p)

def one_job(info,adapter,prompt):
    jobs=info.get("jobs")
    if not isinstance(jobs,list):raise RuntimeError("Unknown Stencil Lab job contract")
    label="F" if adapter else "B"
    match=[j for j in jobs if j.get("label")==label]
    if not adapter and not match and len(jobs)==1:match=jobs[:]
    if len(match)!=1:raise RuntimeError("Expected exactly one "+label+" Stencil Lab job")
    job=dict(match[0],text=prompt,refs=0)
    if adapter and (info.get("education") or {}).get("adapter_id")!=adapter:raise RuntimeError("Adapter identity mismatch before submission")
    info["jobs"]=[job]
    return job["label"]

class Progress:
    """Read Comfy's real JSON websocket events using an isolated client id."""
    def __init__(self,path,client):
        self.path=path;self.client=client;self.sock=None;self.thread=None;self.prompt=None;self.pending=[];self.lock=threading.Lock();self.closed=False
    def open(self):
        try:
            s=socket.create_connection(("127.0.0.1",8188),3);self.sock=s
            key=base64.b64encode(os.urandom(16)).decode()
            s.sendall(f"GET /ws?clientId={self.client} HTTP/1.1\r\nHost: 127.0.0.1:8188\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
            self.reader=s.makefile("rb")
            status=self.reader.readline(4096)
            headers={}
            for _ in range(64):
                l=self.reader.readline(4096)
                if l in (b"\r\n",b""):break
                k,_,v=l.decode("ascii").partition(":");headers[k.lower()]=v.strip()
            expected=base64.b64encode(hashlib.sha1((key+"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
            if b" 101 " not in status or headers.get("sec-websocket-accept")!=expected:raise OSError("Websocket handshake failed")
            s.settimeout(None)
            self.thread=threading.Thread(target=self.read,daemon=True);self.thread.start();return True
        except Exception as e:
            self.close();print("Live sampler unavailable; elapsed time only:",e,flush=True);return False
    def handle(self,obj):
        if obj.get("type")!="progress":return
        d=obj.get("data",{});val=d.get("value");total=d.get("max")
        if type(val)is not int or type(total)is not int or not 0<=val<=total or total<=0:return
        with self.lock:
            if not self.prompt:self.pending=(self.pending+[d])[-128:];return
            if d.get("prompt_id")!=self.prompt:return
            write(self.path,{"prompt_id":self.prompt,"node":d.get("node"),"value":val,"max":total})
    def bind(self,prompt):
        with self.lock:self.prompt=prompt;pending=self.pending;self.pending=[]
        for d in pending:self.handle({"type":"progress","data":d})
    def read(self):
        try:
            while not self.closed:
                h=self.reader.read(2)
                if len(h)!=2:break
                op=h[0]&15;n=h[1]&127
                if n==126:n=struct.unpack("!H",self.reader.read(2))[0]
                elif n==127:n=struct.unpack("!Q",self.reader.read(8))[0]
                if n>16*1024*1024 or h[1]&128:break
                b=self.reader.read(n)
                if op==8:break
                if op==9:
                    mask=os.urandom(4);self.sock.sendall(bytes([0x8a,0x80|len(b)])+mask+bytes(v^mask[i%4] for i,v in enumerate(b)))
                if op==1 and h[0]&128:
                    try:self.handle(json.loads(b))
                    except (ValueError,TypeError):pass
        except (OSError,ValueError,struct.error):pass
    def close(self):
        self.closed=True
        if self.sock:
            try:self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass
            self.sock.close()

def run(req):
    root=Path(req["root"]).resolve();out=Path(req["out"]);opts=req["options"]
    sys.path.insert(0,str(root))
    from backstage2 import worker
    from stencil_lab import studio,lab,server
    if studio.lab is not lab or not callable(lab.execute):raise RuntimeError("Unsupported Stencil Lab interface")
    adapter=opts.get("adapter");prompt=opts["prompt"]
    execute=lab.execute;call=server.Server.call
    progress=Progress(out/"sampler.json",uuid.uuid4().hex)
    submits=0;selected=None
    def guarded_call(self,path,payload=None,timeout=10):
        nonlocal submits
        if path!="/prompt":return call(self,path,payload,timeout)
        if selected is None or submits:raise RuntimeError("Director blocked unexpected additional FLUX submission")
        submits+=1
        if progress.open():
            payload=dict(payload,client_id=progress.client)
        result=call(self,path,payload,timeout)
        if isinstance(result,dict) and result.get("prompt_id"):
            progress.bind(result["prompt_id"])
            write(out/"submission.json",{"prompt_id":result["prompt_id"],"label":selected})
        return result
    def limited(folder,info,client,base):
        nonlocal selected
        selected=one_job(info,adapter,("Transform <ref_image_0> into a hand-engraving stencil. " if adapter else "")+prompt)
        write(out/"single-plan.json",info)
        # studio writes its pre-execution two-job plan; replace with actual plan.
        write(out/"run.json",info)
        return execute(folder,info,client,base)
    lab.execute=limited;server.Server.call=guarded_call
    try:
        try:worker.run(req)
        except Exception as e:
            # Recover only the expected artifact from this fresh run, with verified routing.
            if selected and submits==1 and (out/"submission.json").is_file():
                p=out/(selected+".png")
                if p.is_file():
                    from PIL import Image
                    with Image.open(p) as im:im.verify()
                    info=json.loads((out/"single-plan.json").read_text("utf8"))
                    write(out/"backstage2-result.json",{"candidate":p.name,"education":info.get("education"),"partial_worker_error":str(e)})
                    return
            raise
        if submits!=1 or selected is None:raise RuntimeError("No verified single submission")
        info=json.loads((out/"single-plan.json").read_text("utf8"))
        p=out/(selected+".png")
        from PIL import Image
        with Image.open(p) as im:im.verify()
        write(out/"backstage2-result.json",{"candidate":p.name,"education":info.get("education"),"submissions":submits})
    finally:
        progress.close();lab.execute=execute;server.Server.call=call

if __name__=="__main__":
    run(json.loads(Path(sys.argv[1]).read_text("utf8")))
