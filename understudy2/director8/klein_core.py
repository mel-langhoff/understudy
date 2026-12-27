"""Local ComfyUI API client and native FLUX.2 Klein reference editing graph."""
import base64, hashlib, json, os, socket, struct, threading, time, uuid
from pathlib import Path
from urllib import request, parse, error

UNET="flux-2-klein-4b-fp8.safetensors"
ENCODER="qwen_3_4b.safetensors"
VAE="flux2-vae.safetensors"
DEFAULT_PROMPT=("Convert the supplied photograph into professional pure black and white engraving stencil art. "
"Preserve exact subject, expression, pose, proportions and accessories. Remove the background. "
"Use elegant varied contours, selective solid black shadows, intentional white negative space. "
"No gray washes, gradients, invented objects, borders or lettering.")
SAMPLER="14"
SAVE="16"

def dimensions(width,height,long_edge=512):
    if min(width,height)<=0: raise ValueError("Invalid image dimensions")
    scale=long_edge/max(width,height)
    return tuple(max(16,round(x*scale/16)*16) for x in (width,height))

def graph(image,prompt,width,height,seed,prefix):
    if not prompt.strip(): raise ValueError("Enter an artistic direction.")
    if min(width,height)<16 or width%16 or height%16: raise ValueError("Dimensions must be positive multiples of 16.")
    if not 0<=seed<2**64: raise ValueError("Seed outside uint64 range.")
    def n(kind,**inputs): return {"class_type":kind,"inputs":inputs}
    return {
      "1":n("UNETLoader",unet_name=UNET,weight_dtype="default"),
      "2":n("CLIPLoader",clip_name=ENCODER,type="flux2",device="default"),
      "3":n("VAELoader",vae_name=VAE),
      "4":n("LoadImage",image=image),
      "5":n("ImageScale",image=["4",0],upscale_method="lanczos",width=width,height=height,crop="disabled"),
      "6":n("VAEEncode",pixels=["5",0],vae=["3",0]),
      "7":n("CLIPTextEncode",clip=["2",0],text=prompt),
      "8":n("ConditioningZeroOut",conditioning=["7",0]),
      "9":n("ReferenceLatent",conditioning=["7",0],latent=["6",0]),
      "10":n("ReferenceLatent",conditioning=["8",0],latent=["6",0]),
      "11":n("CFGGuider",model=["1",0],positive=["9",0],negative=["10",0],cfg=1.0),
      "12":n("Flux2Scheduler",steps=4,width=width,height=height),
      "13":n("KSamplerSelect",sampler_name="euler"),
      "14":n("SamplerCustomAdvanced",noise=["17",0],guider=["11",0],sampler=["13",0],sigmas=["12",0],latent_image=["18",0]),
      "15":n("VAEDecode",samples=["14",0],vae=["3",0]),
      "16":n("SaveImage",images=["15",0],filename_prefix=prefix),
      "17":n("RandomNoise",noise_seed=seed),
      "18":n("EmptyFlux2LatentImage",width=width,height=height,batch_size=1),
    }

def validate_graph(g,schema):
    """Check actual advertised required inputs, enums, linked types and output slots."""
    issues=[]
    for nid,node in g.items():
        kind=node["class_type"]; inp=node["inputs"]
        s=schema.get(kind)
        if not s:
            issues.append(f"Missing node: {kind}");continue
        required=s.get("input",{}).get("required",{})
        optional=s.get("input",{}).get("optional",{})
        allowed={**required,**optional}
        for k in required:
            if k not in inp: issues.append(f"{kind}: missing required field {k}")
        for k,v in inp.items():
            if k not in allowed: issues.append(f"{kind}: unsupported input {k}");continue
            spec=allowed[k]; typ=spec[0]
            if isinstance(v,list) and len(v)==2 and isinstance(v[0],str) and isinstance(v[1],int):
                src=g.get(v[0]); outs=schema.get(src["class_type"],{}).get("output",[]) if src else []
                if not src or not 0<=v[1]<len(outs): issues.append(f"{kind}.{k}: broken link {v}")
                elif isinstance(typ,str) and typ not in ("*",outs[v[1]]) and outs[v[1]]!="*": issues.append(f"{kind}.{k}: expected {typ}, got {outs[v[1]]}")
            elif isinstance(typ,list) and v not in typ and kind!="LoadImage": issues.append(f"{kind}.{k}: {v!r} not advertised")
            elif isinstance(v,(int,float)) and len(spec)>1 and isinstance(spec[1],dict):
                bounds=spec[1]
                if v<bounds.get("min",v) or v>bounds.get("max",v): issues.append(f"{kind}.{k}: outside supported range")
    if issues: raise RuntimeError("ComfyUI workflow incompatible:\n"+"\n".join(issues))

class Client:
    def __init__(self,port=8188):
        self.port=int(port);self.base=f"http://127.0.0.1:{self.port}";self.id=uuid.uuid4().hex
        self.opener=request.build_opener(request.ProxyHandler({}))
    def raw(self,path,data=None,headers=None,timeout=15):
        req=request.Request(self.base+path,data=data,headers=headers or {})
        try:
            with self.opener.open(req,timeout=timeout) as r:return r.read()
        except error.HTTPError as e:
            raise RuntimeError(f"ComfyUI HTTP {e.code}: {e.read().decode(errors='replace')}") from e
    def json(self,path,data=None,timeout=15):
        return json.loads(self.raw(path,None if data is None else json.dumps(data).encode(),{"Content-Type":"application/json"},timeout))
    def upload(self,png):
        boundary=uuid.uuid4().hex
        name="klein-"+uuid.uuid4().hex+".png"
        body=(f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\nContent-Type: image/png\r\n\r\n'.encode()+png+
            f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="type"\r\n\r\ninput\r\n--{boundary}--\r\n'.encode())
        result=json.loads(self.raw("/upload/image",body,{"Content-Type":f"multipart/form-data; boundary={boundary}"},60))
        return "/".join(x for x in (result.get("subfolder",""),result["name"]) if x)
    def submit(self,g):
        result=self.json("/prompt",{"prompt":g,"client_id":self.id})
        if result.get("node_errors"): raise RuntimeError(str(result["node_errors"]))
        return result["prompt_id"]
    def history(self,pid):return self.json("/history/"+parse.quote(pid,safe="")).get(pid)
    def cancel(self,pid):
        q=self.json("/queue")
        if any(x[1]==pid for x in q.get("queue_pending",[])):
            self.raw("/queue",json.dumps({"delete":[pid]}).encode(),{"Content-Type":"application/json"})
            # It may have transitioned to running while delete was handled.
            q=self.json("/queue")
        running=q.get("queue_running",[])
        if any(x[1]==pid for x in running):
            if len(running)!=1 or q.get("queue_pending"):
                raise RuntimeError("Other ComfyUI work is queued; cancel from ComfyUI itself to avoid interrupting it.")
            # Modern servers target this prompt; older servers may interrupt globally.
            self.raw("/interrupt",json.dumps({"prompt_id":pid}).encode(),{"Content-Type":"application/json"})
            return "Interrupt requested; waiting for server confirmation."
        return "Removed from queue or already finished."
    def image(self,entry):
        return self.raw("/view?"+parse.urlencode({k:entry[k] for k in ("filename","subfolder","type")}),timeout=60)

def result_entry(history):
    status=history.get("status",{})
    for t,data in status.get("messages",[]):
        if t in ("execution_error","execution_interrupted"):
            raise RuntimeError(f"{t}: {data.get('exception_message',data.get('node_type',''))}")
    if status.get("status_str")=="error": raise RuntimeError("ComfyUI reported execution error: "+str(status))
    images=history.get("outputs",{}).get(SAVE,{}).get("images",[])
    if images:return images[0]
    if status.get("completed"):raise RuntimeError("Completed without a saved image.")
    return None

class WebSocket:
    """Small RFC6455 client for local ComfyUI (no external websocket package)."""
    def __init__(self,port,client_id):
        self.sock=socket.create_connection(("127.0.0.1",port),timeout=5)
        self.buf=b"";self.sock.settimeout(10)
        key=base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET /ws?clientId={client_id} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        while b"\r\n\r\n" not in self.buf:
            chunk=self.sock.recv(4096)
            if not chunk:raise EOFError("WebSocket handshake closed")
            self.buf+=chunk
        head,self.buf=self.buf.split(b"\r\n\r\n",1)
        want=base64.b64encode(hashlib.sha1((key+"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        fields=dict((k.strip().lower(),v.strip()) for k,v in (x.split(":",1) for x in head.decode().split("\r\n")[1:] if ":" in x))
        if b" 101 " not in head.split(b"\r\n")[0] or fields.get("sec-websocket-accept")!=want:raise RuntimeError("WebSocket upgrade failed")
        self.sock.settimeout(None)
    def take(self,n):
        while len(self.buf)<n:
            x=self.sock.recv(min(65536,n-len(self.buf)))
            if not x:raise EOFError("WebSocket closed")
            self.buf+=x
        data,self.buf=self.buf[:n],self.buf[n:];return data
    def send(self,op,data):
        mask=os.urandom(4);n=len(data)
        h=bytes([0x80|op,0x80|n]) if n<126 else bytes([0x80|op,0x80|126])+struct.pack("!H",n)
        self.sock.sendall(h+mask+bytes(x^mask[i%4] for i,x in enumerate(data)))
    def messages(self):
        parts=[];opcode=None
        while True:
            a,b=self.take(2);op=a&15;n=b&127
            if n==126:n=struct.unpack("!H",self.take(2))[0]
            elif n==127:n=struct.unpack("!Q",self.take(8))[0]
            mask=self.take(4) if b&128 else None
            data=self.take(n)
            if mask:data=bytes(x^mask[i%4] for i,x in enumerate(data))
            if op==8:return
            if op==9:self.send(10,data);continue
            if op==10:continue
            if op in (1,2):opcode=op;parts=[data]
            elif op==0:parts.append(data)
            if a&128:
                if opcode==1:yield json.loads(b"".join(parts))
                parts=[];opcode=None
    def close(self):
        try:self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:pass
        self.sock.close()
