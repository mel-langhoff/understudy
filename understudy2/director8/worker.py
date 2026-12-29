import argparse,json,sys,traceback
from pathlib import Path
from .ensemble import run,run_makeup,write
from .portrait import run_portraits

def main():
    p=argparse.ArgumentParser();p.add_argument("request",type=Path);a=p.parse_args()
    out=a.request.parent
    def emit(stage,msg,value,total):print(json.dumps({"stage":stage,"message":msg,"value":value,"total":total}),flush=True)
    try:
        r=json.loads(a.request.read_text("utf8"));record=(run_portraits if "portrait_pairs" in r else run_makeup if "makeup_root" in r else run)(r,out,emit,lambda:(out/"cancel.flag").exists())
        return 1 if record["status"]=="failed_or_partial" else 0
    except Exception as e:
        if not (out/"report.json").exists():
            write(out/"report.json",{"status":"failed_or_partial","error":str(e),"candidates":[],"elapsed_seconds":0})
        emit("error",str(e),0,0);traceback.print_exc();return 1
if __name__=="__main__":sys.exit(main())
