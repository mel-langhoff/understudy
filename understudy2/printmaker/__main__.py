import argparse,json
from pathlib import Path
from . import VERSION,THRESHOLDS,parse_region,sweep
from .guided import guided,parse_zone,MODES

def main():
    p=argparse.ArgumentParser(description="Printmaker 2.0 — CPU proof experiments")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[3])
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("status")
    a=sub.add_parser("sweep")
    a.add_argument("run");a.add_argument("--thresholds",nargs="+",type=int,default=THRESHOLDS)
    a.add_argument("--base",type=int,default=96)
    a.add_argument("--region",action="append",nargs=6,default=[],metavar=("NAME","X0","Y0","X1","Y1","THRESHOLD"))
    a=sub.add_parser("guide");a.add_argument("run");a.add_argument("--base",type=int,default=112);a.add_argument("--zone",nargs=6,action="append",default=[]);a.add_argument("--confirm-alignment",action="store_true");a.add_argument("--regional-base",action="store_true")
    a=p.parse_args()
    try:
        if a.cmd=="status":r={"version":VERSION,"automatic_gpu_jobs":0,"default_thresholds":THRESHOLDS,"manual_regions":True,"source_guided_modes":MODES}
        else:
            full=guided(a.root,a.run,[parse_zone(x) for x in a.zone],a.confirm_alignment,a.base,a.regional_base) if a.cmd=="guide" else sweep(a.root,a.run,a.thresholds,[parse_region(x) for x in a.region],a.base)
            r={"output":full["output"],"comparison":str(Path(full["output"])/"comparison.png"),"automatic_gpu_jobs":0,"approval":full["approval"],
               "candidates":{k:{f:v["measurements"].get(f) for f in ("black_fraction_native","raw_edge_supported_by_proof","black_pixels_removed_vs_saved","black_pixels_added_vs_saved","nonbinary_fraction_native","opened_vs_control","added_vs_control")} for k,v in full["candidates"].items()}}
        print(json.dumps(r,indent=2))
    except (ValueError,OSError,RuntimeError,KeyError,TypeError) as e:raise SystemExit("Printmaker: "+str(e))
if __name__=="__main__":main()
