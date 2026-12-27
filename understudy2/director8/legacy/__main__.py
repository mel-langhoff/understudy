import argparse, json, os, sys
from pathlib import Path
from .bridge import Bridge
from .local import Local
from .run60 import run60,MODES
from .academy import Academy,MATERIALS,STYLES,PROFILES
from .artistry import refinement,lettering,feedback_contract
from PIL import Image
from .stage import status

def default_root():
    path=Path(__file__).resolve().parents[1]/"root.txt"
    return Path(path.read_text("utf-8-sig").strip()) if path.is_file() else Path.home()/ "Documents/coding_projects/backstage"
def main():
    p=argparse.ArgumentParser(description="The Director 6.0. Local intelligent orchestration.")
    p.add_argument("--root",type=Path,default=default_root())
    p.add_argument("--build",type=Path)
    subs=p.add_subparsers(dest="action")
    subs.add_parser("gui")
    subs.add_parser("doctor")
    r=subs.add_parser("run");r.add_argument("--source",required=True,type=Path);r.add_argument("--direction",required=True)
    r.add_argument("--adapter",default="(active)");r.add_argument("--seed",type=int,default=42)
    r.add_argument("--profile",choices=["portrait","animal","scene","general"],default="portrait");r.add_argument("--plan",action="store_true");r.add_argument("--no-vision",action="store_true");r.add_argument("--specialist",action="append",default=[])
    r.add_argument("--revisions",type=int);r.add_argument("--mode",choices=MODES,default="Rehearsal");r.add_argument("--output",type=Path)
    r.add_argument("--material",choices=MATERIALS,default="glass");r.add_argument("--style",choices=STYLES,default="Icon");r.add_argument("--allow-conflict",action="store_true");r.add_argument("--reference-images",action="store_true")
    k=subs.add_parser("academy");k.add_argument("--db",type=Path);ks=k.add_subparsers(dest="lesson",required=True)
    i=ks.add_parser("ingest");i.add_argument("path",type=Path);i.add_argument("--python",type=Path);i.add_argument("--share",action="store_true")
    i=ks.add_parser("search");i.add_argument("query")
    ks.add_parser("rules");ks.add_parser("documents");ks.add_parser("references")
    i=ks.add_parser("teach");i.add_argument("body");i.add_argument("--id");i.add_argument("--share",action="store_true")
    j=ks.add_parser("reference");j.add_argument("path",type=Path);j.add_argument("caption");j.add_argument("--verdict",choices=["approved","rejected"],required=True);j.add_argument("--share",action="store_true")
    for t in (i,j):
        t.add_argument("--material",choices=MATERIALS,default="general");t.add_argument("--profile",choices=PROFILES,default="general");t.add_argument("--style",choices=STYLES,default="general")
    i=ks.add_parser("disable");i.add_argument("id")
    i=ks.add_parser("delete-document");i.add_argument("id")
    i=ks.add_parser("delete-reference");i.add_argument("id")
    for name in ("export","import"):
        i=ks.add_parser(name);i.add_argument("path",type=Path)
    i=ks.add_parser("feedback");i.add_argument("report",type=Path);i.add_argument("candidate");i.add_argument("score",type=int);i.add_argument("--note",default="")
    i=ks.add_parser("rank");i.add_argument("report",type=Path);i.add_argument("kinds",nargs="+")
    bench=subs.add_parser("benchmark-knowledge");bench.add_argument("--manifest",type=Path)
    f=subs.add_parser("refine");f.add_argument("source",type=Path);f.add_argument("output",type=Path);f.add_argument("--threshold",type=int,default=128);f.add_argument("--thickness",type=int,default=0);f.add_argument("--smooth",type=int,default=0);f.add_argument("--box",nargs=4,type=int);f.add_argument("--lettering");f.add_argument("--font",type=Path)
    a=p.parse_args()
    if a.action=="benchmark-knowledge":
        from .academy_benchmark import run
        result=run(a.manifest);print(json.dumps(result,indent=2));return int(bool(result["failed"]))
    if a.action=="refine":
        if a.output.exists():raise ValueError("Output exists; use a new filename")
        with Image.open(a.source) as im:result=refinement(im,a.threshold,a.thickness,a.smooth)
        if a.box is not None or a.lettering is not None:
            if a.box is None or a.lettering is None:raise ValueError("Both box and lettering required")
            result=lettering(result,a.box,a.lettering,a.font)
        result.save(a.output);return 0
    if a.action=="academy":
        db=Academy(a.db or a.root/"output/director-academy/academy.sqlite3");v=a.lesson
        if v=="ingest":result=db.ingest(a.path,a.python,a.share)
        elif v=="search":result=db.retrieve(a.query,10)
        elif v=="rules":result=db.rules()
        elif v=="documents":result=db.documents()
        elif v=="references":result=db.references()
        elif v=="teach":result=db.rule(a.body,a.material,a.profile,a.style,id=a.id,share=a.share)
        elif v=="reference":result=db.reference(a.path,a.caption,a.verdict,a.material,a.profile,a.style,a.share)
        elif v=="disable":result=db.disable(a.id)
        elif v=="delete-document":result=db.delete_document(a.id)
        elif v=="delete-reference":result=db.remove_reference(a.id)
        elif v=="export":result=db.export(a.path)
        elif v=="import":result=db.import_pack(a.path)
        elif v in ("rank","feedback"):
            rec=json.loads(a.report.read_text("utf8"));cfg=feedback_contract(rec)
            if v=="rank":result=db.rankings(cfg,a.kinds)
            else:
                item=next((x for take in rec["attempts"] for x in take["candidates"] if x["image"]==a.candidate),None)
                if not item:raise ValueError("Candidate not recorded in report")
                result=db.feedback(rec["source_sha256"],cfg,item["kind"],a.score,a.note,item["sha256"])
        print(json.dumps(result,indent=2,ensure_ascii=False));return 0
    if a.action in (None,"gui"):
        from .gui import start
        return start(a.root,a.build)
    b=Bridge(a.root,a.build);local=Local()
    if a.action=="doctor":
        data={"root":str(b.root),"build":str(b.build),"specialists":b.inventory(),"adapters":b.adapter_ids(),"stage_manager":status()}
        for k,fn in (("gemma",local.model),("comfy_idle",local.idle)):
            try:data[k]=fn()
            except Exception as exc:data[k]={"error":str(exc)}
        print(json.dumps(data,indent=2));return 0
    stage=status()
    if stage.get("active") or stage.get("recovery"):
        print("Stage Manager reports an active or recovery workload. Finish it first; no work submitted.",file=sys.stderr);return 1
    out,rec=run60(a.source,a.direction,b,local,a.output or b.root/"output/director60",a.adapter,a.mode,emit=lambda *x:print(*x,flush=True),force_revisions=a.revisions,profile=a.profile,planning=a.plan,visual=not a.no_vision,specialists=a.specialist,seed=a.seed,material=a.material,style=a.style,allow_conflict=a.allow_conflict,reference_images=a.reference_images,academy=Academy(b.root/"output/director-academy/academy.sqlite3"))
    print(json.dumps({"status":rec["status"],"report":str(out/"director.json"),"review":str(out/"review.html")}))
    return 0 if rec["status"]=="complete_manual_review" else 1
if __name__=="__main__":raise SystemExit(main())
