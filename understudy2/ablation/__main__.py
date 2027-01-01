import argparse,json,sys
from pathlib import Path
from . import VERSION,plan,run_once
def main():
    p=argparse.ArgumentParser(description="One controlled base FLUX / no-LoRA experiment.")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[3])
    sub=p.add_subparsers(dest="cmd",required=True)
    for name in ("plan","run"):
        a=sub.add_parser(name);a.add_argument("baseline")
        if name=="run":a.add_argument("--confirm",action="store_true")
    sub.add_parser("status");a=p.parse_args()
    try:
        if a.cmd=="status":r={"version":VERSION,"automatic_gpu_jobs":0,"adapter_bypass":True}
        elif a.cmd=="plan":r=plan(a.root,a.baseline)
        else:
            r=run_once(a.root,a.baseline,a.confirm,emit=lambda x:print(x,file=sys.stderr))
            r={k:r[k] for k in ("status","output","comparison","adapter_enabled","baseline","changed_controls","same_raw_pixels","baseline_metrics","candidate_metrics")}
        print(json.dumps(r,indent=2))
    except (ValueError,KeyError,OSError,RuntimeError,TypeError) as e:raise SystemExit("Ablation: "+str(e)+" No automatic retry.")
if __name__=="__main__":main()
