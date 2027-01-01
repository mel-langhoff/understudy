"""Explicit, bounded vision critique via an already running loopback Ollama endpoint."""
from __future__ import annotations
import base64
import http.client
import io
import json
import re
from pathlib import Path
from PIL import Image
from .engine import read_image, digest, director_prompt, validate_model_plan, ACTIONS

PORTS={"Home (local)":11434,"RunPod (existing tunnel)":11435}

def request(port,path,body=None,timeout=12):
    if port not in PORTS.values() or path not in {"/api/tags","/api/show","/api/chat"}:
        raise ValueError("Unsupported endpoint")
    conn=http.client.HTTPConnection("127.0.0.1",port=port,timeout=timeout)
    try:
        conn.request("GET" if body is None else "POST",path,
                     body=None if body is None else json.dumps(body).encode("utf8"),
                     headers={"Content-Type":"application/json","Accept":"application/json"})
        res=conn.getresponse()
        data=res.read(2*1024*1024+1)
        if res.status!=200:raise RuntimeError(f"Ollama returned HTTP {res.status}. Check model availability and connection.")
        if len(data)>2*1024*1024:raise RuntimeError("Ollama response exceeds limit")
        result=json.loads(data)
        if not isinstance(result,dict):raise RuntimeError("Unexpected Ollama response")
        return result
    except (OSError,http.client.HTTPException) as exc:
        raise RuntimeError("Ollama unavailable on the selected loopback port. No model was started or downloaded.") from exc
    finally:conn.close()

def cloud_name(name):
    return bool(re.search(r"(^|[:/_-])cloud($|[:/_-])",name,re.I))

def is_remote(row):
    return bool(row.get("remote_model") or row.get("remote_host") or row.get("remote") or row.get("cloud"))

def installed_names(port):
    rows=request(port,"/api/tags").get("models",[])
    if not isinstance(rows,list):raise ValueError("Unexpected model inventory")
    return sorted({x.get("name") or x.get("model") for x in rows if isinstance(x,dict)
                   and isinstance(x.get("name") or x.get("model"),str)
                   and not is_remote(x) and not cloud_name(x.get("name") or x.get("model"))})

def check_vision(port,model):
    if not isinstance(model,str) or not model or len(model)>180 or cloud_name(model):raise ValueError("Choose an installed non-cloud vision model")
    if model not in installed_names(port):raise ValueError("Model not listed on this endpoint. No model download attempted.")
    meta=request(port,"/api/show",{"model":model})
    caps=meta.get("capabilities")
    if is_remote(meta) or not isinstance(caps,list) or "vision" not in caps:
        raise ValueError("Model does not explicitly advertise vision or is a cloud model. No images sent.")
    return True

def preview_base64(path,expected):
    path=Path(path)
    if digest(path)!=expected:raise ValueError("An image changed after assessment. Reassess before sending.")
    a,_=read_image(path)
    out=io.BytesIO();Image.fromarray(a).save(out,format="PNG")
    if digest(path)!=expected:raise ValueError("Image changed during preview preparation.")
    return base64.b64encode(out.getvalue()).decode("ascii")

SCHEMA={"type":"object","additionalProperties":False,"required":["observations","actions"],
    "properties":{"observations":{"type":"array","items":{"type":"string"},"maxItems":8},
        "actions":{"type":"array","minItems":1,"maxItems":3,"items":{"type":"object","additionalProperties":False,
            "required":["action","reason","evidence","requires_approval"],"properties":{
            "action":{"type":"string","enum":list(ACTIONS)},"reason":{"type":"string"},"evidence":{"type":"string"},
            "requires_approval":{"type":"boolean","const":True}}}}}}

def critique(port,model,source,stencil,report):
    check_vision(port,model)
    images=[preview_base64(source,report["source_sha256"]),preview_base64(stencil,report["stencil_sha256"])]
    body={"model":model,"messages":[{"role":"user","content":director_prompt(report),"images":images}],
          "stream":False,"format":SCHEMA,"options":{"temperature":0.2,"num_predict":1800}}
    result=request(port,"/api/chat",body,timeout=240)
    msg=result.get("message")
    if result.get("done") is not True or not isinstance(msg,dict) or not isinstance(msg.get("content"),str):
        raise RuntimeError("Incomplete critique; nothing was executed")
    try:plan=validate_model_plan(json.loads(msg["content"]))
    except (ValueError,TypeError) as exc:raise RuntimeError("Alphonse returned an invalid review plan. No actions executed.") from exc
    return {"schema":1,"model":model,"endpoint":"home" if port==11434 else "existing_runpod_tunnel",
        "source_sha256":report["source_sha256"],"stencil_sha256":report["stencil_sha256"],"plan":plan}
