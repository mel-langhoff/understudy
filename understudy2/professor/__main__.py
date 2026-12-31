import argparse,json
from pathlib import Path
from . import status,catalog,assign,sources,plan,latest,assess,lessons,experience,home,DISCIPLINES,summary
from ..auditor.memory import recent_audits
def main():
    parser=argparse.ArgumentParser(description="Alphonse — Professor 2.0")
    parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    sub=parser.add_subparsers(dest="cmd",required=True)
    for name in ("status","books","latest","audits","experience","lessons","enable","disable"):sub.add_parser(name)
    a=sub.add_parser("assign");a.add_argument("book");a.add_argument("discipline",choices=(*DISCIPLINES,"auto"))
    a=sub.add_parser("study");a.add_argument("query");a.add_argument("--discipline",choices=DISCIPLINES)
    a=sub.add_parser("plan");a.add_argument("audit_id",type=int,nargs="?");a.add_argument("--summary",action="store_true")
    a=sub.add_parser("evaluate");a.add_argument("plan_id");a.add_argument("candidate_audit_id",type=int)
    args=parser.parse_args();b=args.root/"backstage"
    try:
        if args.cmd=="status":out=status(b)
        elif args.cmd=="books":out=catalog(b)
        elif args.cmd=="assign":out=assign(b,args.book,args.discipline)
        elif args.cmd=="study":out=sources(b,args.query,args.discipline)
        elif args.cmd=="latest":out=latest(b)
        elif args.cmd=="audits":out=[{key:r[key] for key in ("id","run_id","material","profile","variant","threshold","created")} for r in recent_audits(b,30)]
        elif args.cmd=="experience":out=experience(b)
        elif args.cmd=="lessons":out=lessons(b)
        elif args.cmd=="evaluate":out=assess(b,args.plan_id,args.candidate_audit_id)
        elif args.cmd in ("enable","disable"):
            p=home(b)/"disabled";p.parent.mkdir(parents=True,exist_ok=True)
            if args.cmd=="disable":p.touch()
            else:p.unlink(missing_ok=True)
            out={"enabled":args.cmd=="enable"}
        elif args.cmd=="plan":
            i=args.audit_id
            if i is None:
                rows=recent_audits(b,1)
                if not rows:raise ValueError("No saved audits yet. Audit an original take in Understudy.")
                i=rows[0]["id"]
            out=plan(b,i)
            if args.summary:print(summary(out));return
        print(json.dumps(out,indent=2,ensure_ascii=False))
    except (ValueError, OSError) as exc:raise SystemExit("Professor: "+str(exc))
if __name__=="__main__":main()
