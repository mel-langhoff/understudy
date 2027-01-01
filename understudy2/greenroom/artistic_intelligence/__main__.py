import argparse
import json
from pathlib import Path
from .engine import assess, director_prompt, validate_model_plan, STYLE_PRESETS, ISSUES
from .memory import default_db, remember, counts, list_feedback

def write_json(path,payload):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("x",encoding="utf8") as f:json.dump(payload,f,indent=2,ensure_ascii=True);f.write("\n")

def read_json(path):return json.loads(Path(path).read_text(encoding="utf8"))

def main():
    p=argparse.ArgumentParser(description="Local Alphonse artistic judgment pilot; no rendering or GPU use")
    p.add_argument("--db",type=Path,default=default_db(),help="Optional local feedback DB path")
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("assess")
    a.add_argument("source",type=Path);a.add_argument("stencil",type=Path)
    a.add_argument("--style",choices=sorted(STYLE_PRESETS),default="icon")
    a.add_argument("--roi",type=float,nargs=4,metavar=("X","Y","W","H"))
    a.add_argument("--aligned",action="store_true",help="Only specify when photos have matching framing and registration")
    a.add_argument("--lora",choices=["on","off"])
    a.add_argument("--out",type=Path,required=True)
    f=sub.add_parser("feedback")
    f.add_argument("report",type=Path);f.add_argument("--issue",choices=sorted(ISSUES),required=True);f.add_argument("--note",default="")
    m=sub.add_parser("memory");m.add_argument("--style",choices=sorted(STYLE_PRESETS),default="icon")
    t=sub.add_parser("prompt");t.add_argument("report",type=Path)
    v=sub.add_parser("validate-plan");v.add_argument("plan",type=Path)
    x=p.parse_args()
    if x.command=="assess":
        report=assess(x.source,x.stencil,style=x.style,roi=x.roi,aligned=x.aligned,lora=x.lora,preferences=counts(x.db,x.style))
        write_json(x.out,report)
        print("Saved:",x.out)
        print("Stencil ink coverage:",round(100*report["stencil_metrics"]["ink_fraction"],1),"%")
        for finding in report["findings"]:print("-",finding["detail"])
        print("Artist review plan:")
        for a in report["review_plan"]:print(" ",a["action"],"-",a["reason"])
    elif x.command=="feedback":
        report=read_json(x.report);remember(x.db,report,x.issue,x.note)
        print("Feedback saved locally. Future assessments of",report["style"],"can use its issue category.")
    elif x.command=="memory":
        print(json.dumps({"counts":counts(x.db,x.style),"entries":list_feedback(x.db,x.style)},indent=2,ensure_ascii=True))
    elif x.command=="prompt":print(director_prompt(read_json(x.report)))
    else:
        validate_model_plan(read_json(x.plan));print("Review plan valid. No actions executed.")

if __name__=="__main__":
    try:main()
    except (ValueError,OSError,KeyError) as e:raise SystemExit(str(e))
