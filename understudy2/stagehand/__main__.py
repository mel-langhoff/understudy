import argparse,json
from . import PROFILES,VERSION
from .audit import audit,compare
def main():
    p=argparse.ArgumentParser(description="Alphonse — Stagehand")
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("status")
    a=sub.add_parser("audit");a.add_argument("folder")
    c=sub.add_parser("compare");c.add_argument("left");c.add_argument("right")
    arg=p.parse_args()
    result={"version":VERSION,"profiles":PROFILES,"automatic_gpu_jobs":0} if arg.cmd=="status" else audit(arg.folder) if arg.cmd=="audit" else compare(arg.left,arg.right)
    print(json.dumps(result,indent=2,ensure_ascii=False))
if __name__=="__main__":main()
