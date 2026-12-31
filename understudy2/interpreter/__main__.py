import argparse,json
from pathlib import Path
from . import compile_prompt,GLOSSARY,REGIONS,VERSION,summary

def read_inventory(path):
    text=Path(path).read_text(encoding="utf-8-sig")
    if path.lower().endswith(".json"):
        obj=json.loads(text)
        return obj.get("approved_inventory",obj.get("items")) if isinstance(obj,dict) else obj
    items=[]
    for line in text.splitlines():
        if not line.strip():continue
        parts=[x.strip() for x in line.split("|")]
        if len(parts)!=3:raise ValueError("Use region | fact | instruction lines.")
        items.append(dict(zip(("region","fact","instruction"),parts)))
    return items

def main():
    p=argparse.ArgumentParser(description="Alphonse — The Interpreter")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("glossary");sub.add_parser("status")
    s=sub.add_parser("preview");s.add_argument("inventory");s.add_argument("--json",action="store_true");s.add_argument("--artist-edited",action="store_true");s.add_argument("--no-library",action="store_true");s.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.cmd=="glossary":print(json.dumps(GLOSSARY,indent=2));return
    if a.cmd=="status":print(json.dumps({"version":VERSION,"compiler":"source-bound tonal hierarchy and textbook concept selection","retrieval":"local keyword, enabled books and built-in volumes","extra_model_calls":0,"supported_regions":REGIONS},indent=2));return
    items=read_inventory(a.inventory)
    if a.artist_edited:
        for i in items:i["artist_instruction"]=True
    result=compile_prompt(items,backstage=None if a.no_library else a.root/"backstage")
    if a.output:
        with a.output.open("x",encoding="utf8") as f:f.write(result.prompt+"\n")
    print(json.dumps(result.to_dict(),ensure_ascii=False,indent=2) if a.json else result.prompt+"\n\n"+summary(result.to_dict())+"\n"+"\n".join(result.warnings))
if __name__=="__main__":main()
