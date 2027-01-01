import argparse,json
from pathlib import Path
from . import library,lessons,search,disabled
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2]);s=p.add_subparsers(dest='cmd',required=True)
for n in ('status','enable','disable'):s.add_parser(n)
a=s.add_parser('preview');a.add_argument('stage',choices=['inventory','review','chat']);a.add_argument('--query',default='')
a=s.add_parser('search');a.add_argument('query');a=p.parse_args();b=a.root/'backstage';m=b/'output/director-command/disabled'
if a.cmd=='enable':m.unlink(missing_ok=True)
if a.cmd=='disable':m.parent.mkdir(parents=True,exist_ok=True);m.touch()
out=lessons(b,a.stage,query=a.query) if a.cmd=='preview' else search(a.query) if a.cmd=='search' else {'enabled':not disabled(b),'volume':'The Art of Command','knowledge':len(library()),'model_training':False,'new_tools_enabled':False}
print(json.dumps(out,ensure_ascii=False,indent=2))
