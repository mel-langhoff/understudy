import argparse,json,sqlite3
from pathlib import Path
from . import VERSION,THEMES,KINDS,path,config,set_config,memories,remember,edit,forget,context,handle

def main():
    p=argparse.ArgumentParser(description="Alphonse — Green Room (local conversation personality)")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[3])
    s=p.add_subparsers(dest="cmd",required=True)
    for name in ("status","memories","enable","disable"):s.add_parser(name)
    a=s.add_parser("remember");a.add_argument("text");a.add_argument("--kind",choices=KINDS,default="memory");a.add_argument("--label")
    a=s.add_parser("edit");a.add_argument("id",type=int);a.add_argument("text");a.add_argument("--label")
    a=s.add_parser("forget");a.add_argument("target")
    a=s.add_parser("theme");a.add_argument("name",choices=THEMES)
    a=s.add_parser("preview");a.add_argument("text");a.add_argument("--persona",default="Art Director")
    a=s.add_parser("command");a.add_argument("text")
    a=s.add_parser("chat");a.add_argument("text");a.add_argument("--model",choices=("gemma3:4b","qwen3:8b"))
    a=s.add_parser("talk");a.add_argument("--model",choices=("gemma3:4b","qwen3:8b"))
    args=p.parse_args();b=args.root.resolve()/"backstage"
    try:
        if args.cmd=="status":out={"version":VERSION,**config(b),"database":str(path(b)),"automatic_memory_capture":False,"artwork_tools_added":0,"themes":list(THEMES)}
        elif args.cmd=="memories":out=memories(b)
        elif args.cmd=="remember":out=remember(b,args.text,args.kind,args.label)
        elif args.cmd=="edit":edit(b,args.id,args.text,args.label);out={"edited":args.id}
        elif args.cmd=="forget":out=forget(b,args.target)
        elif args.cmd=="theme":set_config(b,"theme",args.name);out=config(b)
        elif args.cmd in ("enable","disable"):set_config(b,"enabled","1" if args.cmd=="enable" else "0");out=config(b)
        elif args.cmd=="preview":out=context(b,args.text,args.persona)
        elif args.cmd=="command":out=handle(b,args.text) or "Not a Green Room command. Use remember that ..., forget memory ID, or /theme NAME."
        else:
            # Same local model and existing job guard. No artwork actions executed.
            try:from ..director28 import brain
            except ModuleNotFoundError as e:
                if e.name not in ("understudy2.director28","understudy2.director28.brain"):raise
                from ..artist28 import brain
            pref=brain.settings()
            if args.cmd=="talk":
                print("Alphonse • Green Room (offline text chat). Type /quit to leave.")
                history=[]
                while True:
                    try:line=input("Mel > ").strip()
                    except (EOFError,KeyboardInterrupt):break
                    if line in ("/quit","/exit"):break
                    if not line:continue
                    try:
                        r=brain.ask(line,args.model or pref["model"],pref["persona"],{},history,[],b,prefs=pref)
                        print("Alphonse > "+r["reply"])
                        history=(history+[{"role":"user","content":line},{"role":"assistant","content":r["reply"]}])[-6:]
                    except (OSError,RuntimeError,ValueError,sqlite3.Error) as e:print("Green Room: "+str(e))
                return
            r=brain.ask(args.text,args.model or pref["model"],pref["persona"],{},[],[],b,prefs=pref)
            out=r["reply"]
        print(out if isinstance(out,str) else json.dumps(out,indent=2,ensure_ascii=False))
    except (ValueError,OSError,RuntimeError,sqlite3.Error) as e:raise SystemExit("Green Room: "+str(e))
if __name__=="__main__":main()
