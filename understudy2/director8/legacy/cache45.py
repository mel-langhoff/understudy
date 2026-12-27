import json,hashlib,os
from pathlib import Path
def key(*values):return hashlib.sha256(json.dumps(values,sort_keys=True,default=str).encode()).hexdigest()
def load(folder,k):
    try:return json.loads((Path(folder)/f"{k}.json").read_text("utf8"))
    except (OSError,ValueError):return None
def save(folder,k,data):
    p=Path(folder);p.mkdir(parents=True,exist_ok=True);tmp=p/(k+".tmp");tmp.write_text(json.dumps(data),encoding="utf8");os.replace(tmp,p/(k+".json"))
