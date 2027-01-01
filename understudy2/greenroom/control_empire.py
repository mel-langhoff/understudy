"""Opt-in Empire chat across an authenticated SSH tunnel, never a public API."""
import http.client
import json
from . import connected, supervisor, handle

MODE = "Empire · RunPod"
MODEL = "gemma3:27b"
PORT = 11435
RATE = "RunPod billed until you stop/terminate it."
# Gemma GUI connection update v1

def probe(connection=http.client.HTTPConnection):
    """Check the existing authenticated loopback tunnel; never start a Pod."""
    c = connection("127.0.0.1", PORT, timeout=8)
    try:
        c.request("GET", "/api/tags")
        r = c.getresponse()
        if r.status != 200:
            raise RuntimeError(f"Gemma connection check returned HTTP {r.status}.")
        raw = r.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise RuntimeError("Model list too large.")
        rows = json.loads(raw).get("models", [])
        if not any(isinstance(m, dict) and MODEL in (m.get("name"), m.get("model")) for m in rows):
            raise RuntimeError("Tunnel connected, but gemma3:27b is not installed on this server.")
        return "Gemma 27B connected · Empire selected. Send a message to test inference."
    except (OSError, http.client.HTTPException) as e:
        raise RuntimeError("Cannot reach Gemma at 127.0.0.1:11435. Check that the existing RunPod Pod and SSH tunnel are running.") from e
    finally:
        c.close()

def stream(body, emit, connection=http.client.HTTPConnection):
    probe(connection)
    c = connection("127.0.0.1", PORT, timeout=420)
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
    except TimeoutError as e:
        raise RuntimeError("Gemma was reachable, but inference timed out after 7 minutes of inactivity. Check RunPod logs and GPU activity; no new Pod was launched.") from e
    except (OSError, http.client.HTTPException) as e:
        raise RuntimeError("Gemma connection interrupted after the tunnel check. Check the running Pod and SSH window; no new Pod was launched.") from e
    finally:
        c.close()

def reply(backstage, text, persona, history, emit, request=stream):
    direct=handle(backstage,text)
    if direct is None: direct=supervisor.respond(backstage,text)
    if direct is not None:
        emit(direct); return direct
    body={"model":MODEL,"messages":connected.messages(backstage,text,persona,history),
          "stream":True,"keep_alive":"15m","options":{"num_ctx":8192,"num_predict":512,"temperature":0.4}}
    from .reply_style import polished
    return polished(request,body,emit)

# Alphonse natural chat v1
