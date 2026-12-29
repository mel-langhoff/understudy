"""Use the recovered Dress Rehearsal manifest. Only explicit artist ratings influence selection."""
import hashlib,json,os
from pathlib import Path
def sha(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def cases(manifest):
    manifest=Path(manifest).resolve();root=manifest.parent;rows=json.loads(manifest.read_text("utf-8-sig"))
    result={}
    for r in rows:
        p=(root/r["path"]).resolve()
        if not p.is_relative_to(root):raise ValueError("Unsafe benchmark path")
        if r["id"] in result:raise ValueError("Duplicate case")
        result[r["id"]]={**r,"source":p}
    return result
def case(manifest,id):
    r=cases(manifest)[id]
    if sha(r["source"])!=r["sha256"]:raise ValueError("Benchmark photograph hash mismatch")
    return r
def read_ratings(path):
    try:return json.loads(Path(path).read_text("utf8"))
    except FileNotFoundError:return []
def save_rating(path,report,score):
    if type(score) is not int or not 1<=score<=5:raise ValueError("Rating 1-5 required")
    rec=json.loads(Path(report).read_text("utf8"));b=rec.get("benchmark")
    if not b or rec["status"]!="complete_manual_review":raise ValueError("Rate a completed Dress Rehearsal run")
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);rows=read_ratings(p)
    item=dict(case=b["id"],source=rec["source_sha256"],category=b["category"],suite=b["suite"],mode=rec["mode"],protocol=rec["protocol"],adapter=rec["adapter"],identity=rec["adapter_identity"],score=score,direction=rec["direction"],report=str(report))
    rows=[r for r in rows if not all(r.get(k)==item[k] for k in ("source","mode","protocol","adapter","identity","suite"))]+[item]
    temp=p.with_suffix(".tmp");temp.write_text(json.dumps(rows,indent=2),encoding="utf8");os.replace(temp,p)
def select(rows,category,mode,protocol,identities,suite):
    if protocol.endswith("-custom"):return None
    groups={}
    for r in rows:
        a=r.get("adapter")
        if (r.get("category")==category and r.get("mode")==mode and r.get("protocol")==protocol and r.get("suite")==suite
            and isinstance(r.get("direction"),str) and a in identities and r.get("identity")==identities[a] and identities[a] and type(r.get("score")) is int and 1<=r["score"]<=5):
            groups.setdefault(a,{})[(r["source"],r.get("direction"))]=r["score"]
    if len(groups)<2:return None
    common=set.intersection(*(set(g) for g in groups.values()))
    if len(common)<3:return None
    return max(sorted(groups),key=lambda a:sum(groups[a][k] for k in common)/len(common))
