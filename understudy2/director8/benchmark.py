"""Opt-in matched Dress Rehearsal runner; never downloads or changes training state."""
import argparse,json,hashlib
from pathlib import Path
from .ensemble import run,write,COMPARE

def cases(manifest,ids):
    root=manifest.resolve().parent
    rows=json.loads(manifest.read_text("utf8"))
    if not isinstance(rows,list) or len({r["id"] for r in rows})!=len(rows):raise ValueError("Invalid manifest")
    found=[]
    for row in rows:
        if row["id"] not in ids:continue
        p=(root/row["path"]).resolve()
        if not p.is_relative_to(root):raise ValueError("Source outside manifest root")
        with p.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
        if digest!=row["sha256"]:raise ValueError("Source checksum mismatch: "+row["id"])
        found.append((row["id"],p))
    if len(found)!=len(set(ids)):raise ValueError("Missing requested case IDs")
    return found
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path);p.add_argument("--case",action="append",required=True);p.add_argument("--request",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    selected=cases(a.manifest,a.case);template=json.loads(a.request.read_text("utf8"))
    a.out.mkdir(parents=True,exist_ok=False);summary=[]
    for key,source in selected:
        if "/" in key or "\\" in key or key in (".",".."):raise ValueError("Invalid case ID")
        if (a.out/"cancel.flag").exists():break
        r={**template,"source":str(source),"engine":COMPARE,"revision":False,"edit_box":None,"protect_box":None,"adapter":""}
        rec=run(r,a.out/key,lambda stage,msg,v,t:print(key,stage,msg,flush=True),lambda:(a.out/"cancel.flag").exists())
        summary.append({"case":key,"status":rec["status"],"elapsed_seconds":rec["elapsed_seconds"],"report":key+"/report.json"})
        write(a.out/"benchmark.json",summary)
        if rec["status"]!="complete_manual_review":break
if __name__=="__main__":main()
