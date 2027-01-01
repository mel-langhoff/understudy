"""Opt-in Empire chat across an authenticated SSH tunnel, never a public API."""
import http.client
import json
from . import connected, supervisor, handle

MODE = "Empire · RunPod"
MODEL = "gemma3:27b"
PORT = 11435
RATE = "RunPod billed until you stop/terminate it."
def stream(body, emit, connection=http.client.HTTPConnection):
    c = connection("127.0.0.1", PORT, timeout=120)
    try:
        c.request("POST", "/api/chat", json.dumps(body, ensure_ascii=False).encode(), {"Content-Type":"application/json"})
        r = c.getresponse()
        if r.status != 200:
            raise RuntimeError(f"Empire HTTP {r.status}; check the tunnel and installed model.")
        chunks, size, done = [], 0, False
        while True:
            line = r.readline(65537)
            if not line: break
            if len(line) > 65536: raise RuntimeError("Empire response line too large.")
            o = json.loads(line)
            if not isinstance(o, dict) or o.get("error"): raise RuntimeError("Empire model returned an error.")
            part = (o.get("message") or {}).get("content", "")
            if not isinstance(part, str): raise RuntimeError("Invalid Empire response.")
            if part:
                size += len(part)
                if size > 16000: raise RuntimeError("Empire reply exceeded limit.")
                chunks.append(part); emit(part)
            if o.get("done") is True:
                done = True; break
        if not done or not "".join(chunks).strip(): raise RuntimeError("Empire reply incomplete.")
        return "".join(chunks).strip()
    except OSError as e:
        raise RuntimeError("Empire tunnel unavailable; no Pod was launched. Use Fast CPU or connect your running Pod.") from e
    finally:
        c.close()

def reply(backstage, text, persona, history, emit, request=stream):
    direct=handle(backstage,text)
    if direct is None: direct=supervisor.respond(backstage,text)
    if direct is not None:
        emit(direct); return direct
    body={"model":MODEL,"messages":connected.messages(backstage,text,persona,history),
          "stream":True,"keep_alive":"3m","options":{"num_ctx":8192,"num_predict":1000,"temperature":0.4}}
    return request(body,emit)
