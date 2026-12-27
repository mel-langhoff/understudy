"""Fixed loopback endpoints; no cloud fallback, downloads or subprocess commands from AI."""
import base64, http.client, io, json, time
from PIL import Image, ImageOps

MODEL = "gemma3:4b"

def request(port, path, payload=None, timeout=15, token=None):
    if port not in (11434,8188,8765):
        raise ValueError("Unsupported service")
    headers = {"Content-Type":"application/json"}
    if token: headers["X-Stage-Token"] = token
    c = http.client.HTTPConnection("127.0.0.1",port,timeout=timeout)
    try:
        c.request("GET" if payload is None else "POST",path,
                  None if payload is None else json.dumps(payload),headers)
        r = c.getresponse()
        raw = r.read(8*1024*1024+1)
        if len(raw)>8*1024*1024: raise RuntimeError("Oversized local response")
        if r.status not in range(200,300):
            raise RuntimeError(f"Local service {port} {path}: HTTP {r.status}: {raw[:400].decode(errors='replace')}")
        obj = json.loads(raw) if raw else {}
        if not isinstance(obj,dict): raise RuntimeError("Invalid local response")
        return obj
    finally: c.close()

def image64(path):
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((640,640))
        buf = io.BytesIO()
        im.save(buf,format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")

class Local:
    def __init__(self, call=request, sleep=time.sleep):
        self.call,self.sleep = call,sleep
        self.vision_used = False

    def model(self):
        for row in self.call(11434,"/api/tags").get("models",[]):
            if MODEL in (row.get("name"),row.get("model")):
                if row.get("remote_host") or row.get("remote_model"):
                    raise RuntimeError("Cloud model is not allowed")
                return {"name":MODEL,"digest":row.get("digest"),"size":row.get("size")}
        raise RuntimeError("Gemma 3 4B not installed. In Ollama: ollama pull gemma3:4b (one-time download).")

    def loaded(self):
        rows = self.call(11434,"/api/ps").get("models")
        if not isinstance(rows,list): raise RuntimeError("Invalid Ollama running model list")
        return [m for m in rows if isinstance(m,dict)]

    def idle(self):
        q = self.call(8188,"/queue")
        if any(not isinstance(q.get(k),list) for k in ("queue_running","queue_pending")):
            raise RuntimeError("Invalid ComfyUI queue response")
        return not(q["queue_running"] or q["queue_pending"])

    def require_idle(self):
        if not self.idle(): raise RuntimeError("ComfyUI is busy. Wait for its current job; nothing was canceled.")

    def free_comfy(self):
        self.require_idle()
        self.call(8188,"/free",{"unload_models":True,"free_memory":True})
        self.sleep(2)
        self.require_idle()
        # /free is asynchronous. This is a request, not proof of zero GPU allocation.

    def release_gemma(self):
        # Only unload the model used by this run, never another tag/process.
        if not self.vision_used: return
        for i in range(31):
            matches = [m for m in self.loaded() if MODEL in (m.get("name"),m.get("model"))]
            if not matches: return
            if i == 0:
                self.call(11434,"/api/generate",{"model":MODEL,"keep_alive":0,"stream":False},timeout=60)
            self.sleep(1)
        raise RuntimeError("Gemma still loaded after unload request. No next model stage was started.")

    def ask(self, prompt, image, schema=None):
        self.model()
        self.vision_used=True
        body={"model":MODEL,"messages":[{"role":"user","content":prompt,"images":[image64(image)]}],
              "stream":False,"keep_alive":0,"options":{"num_gpu":0,"num_ctx":4096,"num_predict":700,"temperature":0}}
        if schema is not None: body["format"]=schema
        try:
            obj=self.call(11434,"/api/chat",body,timeout=900)
            content=obj.get("message",{}).get("content")
            if not isinstance(content,str) or not content.strip(): raise RuntimeError("Empty Gemma response")
            return content
        finally:
            # For failures, do not continue if model state cannot be established.
            self.release_gemma()
