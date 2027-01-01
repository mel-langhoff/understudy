"""Auditor 2.0 CLI extensions."""
import argparse,json
from pathlib import Path
from PIL import Image
from . import VERSION
from .memory import status,recent,recent_audits,recommend,location
from .critical import image_metrics
from .artist import saved_override,CAUSES
def main():
    p=argparse.ArgumentParser(description="Alphonse — Auditor 2.0")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("status")
    for n in ("recent","audits"):
        r=sub.add_parser(n);r.add_argument("--limit",type=int,default=10)
    r=sub.add_parser("recommend");r.add_argument("--material",default="glass",choices=("glass","ceramic","wood","bone","general"))
    r=sub.add_parser("inspect");r.add_argument("source");r.add_argument("raw");r.add_argument("proof");r.add_argument("--box",nargs=4,type=float)
    r=sub.add_parser("veto");r.add_argument("audit_id",type=int);r.add_argument("--item",type=int,required=True);r.add_argument("--cause",choices=CAUSES,required=True);r.add_argument("--evidence",required=True);r.add_argument("--severity",choices=("partial","fail"),default="fail")
    a=p.parse_args();b=a.root/"backstage"
    try:
        if a.cmd=="status":out=dict(version=VERSION,database=str(location(b)),**status(b))
        elif a.cmd=="recent":out=recent(b,a.limit)
        elif a.cmd=="audits":out=recent_audits(b,a.limit)
        elif a.cmd=="recommend":out=recommend(b,a.material)
        elif a.cmd=="inspect":
            with Image.open(a.source) as s,Image.open(a.raw) as r,Image.open(a.proof) as f:out=image_metrics(s,r,f,a.box)
        else:out=saved_override(b,a.audit_id,a.item,a.cause,a.evidence,a.severity)
        print(json.dumps(out,indent=2,ensure_ascii=False))
    except (ValueError,OSError) as exc:raise SystemExit("Auditor: "+str(exc))
