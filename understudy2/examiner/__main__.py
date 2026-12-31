import argparse,json
from pathlib import Path
from . import VERSION,enabled,summary
def main():
    p=argparse.ArgumentParser(description="Alphonse — The Examiner")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    s=p.add_subparsers(dest="cmd",required=True)
    for name in ("status","enable","disable"):s.add_parser(name)
    a=s.add_parser("artwork");a.add_argument("run")
    a=s.add_parser("report");a.add_argument("json_file",type=Path)
    a=p.parse_args();b=a.root/"backstage";marker=b/"output/director-examiner/disabled"
    if a.cmd=="enable":marker.unlink(missing_ok=True)
    if a.cmd=="disable":marker.parent.mkdir(parents=True,exist_ok=True);marker.touch()
    if a.cmd=="artwork":
        from .style_gate import inspect_folder
        from ..laboratory import resolve
        print(json.dumps(inspect_folder(resolve(a.root,a.run)),indent=2));return
    if a.cmd=="report":
        data=json.loads(a.json_file.read_text("utf-8"));report=data.get("examiner",data)
        print(summary(report))
    else:print(json.dumps({"version":VERSION,"enabled":enabled(b),"max_valid_vision_passes":2,"cpu_only":True,"automatic_approval":False,"raw_artwork_style_gate":True},indent=2))
if __name__=="__main__":main()
