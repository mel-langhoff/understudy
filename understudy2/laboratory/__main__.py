import argparse,json,sys
from pathlib import Path
from . import VERSION,runs,resolve,inspect,compare,plan,run_candidate,dataset
def main():
    p=argparse.ArgumentParser(description="Alphonse — Laboratory / LoRA Diagnostic 1.2")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[3],help="Directory containing the working backstage and Understudy repository")
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("runs");a.add_argument("--limit",type=int,default=15)
    for n in ("inspect","plan"):
        a=sub.add_parser(n);a.add_argument("baseline")
        if n=="inspect":a.add_argument("--box",type=float,nargs=4)
    a=sub.add_parser("compare");a.add_argument("baseline");a.add_argument("candidate");a.add_argument("--box",type=float,nargs=4);a.add_argument("--control",choices=("strength","denoise","prompt_text"),default="strength")
    a=sub.add_parser("run");a.add_argument("baseline");g=a.add_mutually_exclusive_group(required=True);g.add_argument("--strength",type=float);g.add_argument("--denoise",type=float);g.add_argument("--prompt-file",type=Path);a.add_argument("--confirm",action="store_true")
    a=sub.add_parser("dataset");a.add_argument("folder");a.add_argument("--limit",type=int,default=500)
    sub.add_parser("status")
    a=p.parse_args();root=a.root.resolve()
    try:
        if a.cmd=="status":out={"version":VERSION,"working_root":str(root),"automatic_gpu_jobs":0,"strength_range":[.5,1.],"denoise_range":[.5,.95]}
        elif a.cmd=="runs":out=runs(root,max(1,min(100,a.limit)))
        elif a.cmd=="dataset":out=dataset(a.folder,max(1,min(1000,a.limit)))
        elif a.cmd=="inspect":out=inspect(resolve(root,a.baseline),a.box)
        elif a.cmd=="plan":out=plan(resolve(root,a.baseline))
        elif a.cmd=="compare":out=compare(resolve(root,a.baseline),resolve(root,a.candidate),a.box,a.control)
        else:out=run_candidate(root,resolve(root,a.baseline),a.strength,a.confirm,emit=lambda x:print(x,file=sys.stderr),denoise=a.denoise,prompt_text=a.prompt_file.read_text(encoding="utf-8-sig").strip() if a.prompt_file else None)
        print(json.dumps(out,indent=2,ensure_ascii=False))
    except (ValueError,KeyError,OSError,RuntimeError,TypeError) as e:
        raise SystemExit("Laboratory: "+str(e)+". No automatic retry.")
if __name__=="__main__":main()
