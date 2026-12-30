import argparse,json
from pathlib import Path
from . import DATA,library,lessons,search,disabled
p=argparse.ArgumentParser(description='Alphonse Volume II — local executive knowledge')
p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2])
s=p.add_subparsers(dest='cmd',required=True)
for n in ('status','enable','disable'):s.add_parser(n)
a=s.add_parser('preview');a.add_argument('stage',choices=['inventory','review','chat']);a.add_argument('--query',default='')
a=s.add_parser('search');a.add_argument('query')
a=s.add_parser('exam');a.add_argument('--number',type=int,default=1);a.add_argument('--answer',action='store_true')
a=p.parse_args();backstage=a.root/'backstage';marker=backstage/'output/director-playbook/disabled'
if a.cmd=='enable':marker.unlink(missing_ok=True);out={'enabled':True}
elif a.cmd=='disable':marker.parent.mkdir(parents=True,exist_ok=True);marker.touch();out={'enabled':False}
elif a.cmd=='status':
    out={'enabled':not disabled(backstage),'volume':'The Director’s Playbook','knowledge':len(library()),'diagnostics':sum(1 for x in (DATA/'failure_diagnostics.jsonl').read_text('utf8').splitlines() if x.strip()),'exam_questions':len(json.loads((DATA/'executive_examinations.json').read_text('utf8'))['questions']),'new_tools_enabled':False,'model_training':False}
elif a.cmd=='preview':out=lessons(backstage,a.stage,query=a.query)
elif a.cmd=='search':out=search(a.query)
else:
    rows=json.loads((DATA/'executive_examinations.json').read_text('utf8'))['questions']
    if not 1<=a.number<=len(rows):raise SystemExit('No such question')
    row=rows[a.number-1]
    out=row if a.answer else {k:v for k,v in row.items() if k in ('id','question_id','question','category','prompt','task')}
print(json.dumps(out,ensure_ascii=False,indent=2))
