import argparse,json
from pathlib import Path
from . import DATA,library,search,teaching,disabled
p=argparse.ArgumentParser(description='Alphonse doctorate — Volume I, no weight training')
p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2])
s=p.add_subparsers(dest='cmd',required=True)
for n in ('status','enable','disable'):s.add_parser(n)
a=s.add_parser('search');a.add_argument('query');a.add_argument('--category')
a=s.add_parser('preview');a.add_argument('stage',choices=['inventory','review','chat']);a.add_argument('--query',default='')
a=s.add_parser('exam');a.add_argument('--category');a.add_argument('--number',type=int,default=1);a.add_argument('--answer',action='store_true')
a=p.parse_args();backstage=a.root/'backstage';marker=backstage/'output/director-doctrine/disabled'
if a.cmd=='enable':marker.unlink(missing_ok=True);o={'enabled':True}
elif a.cmd=='disable':marker.parent.mkdir(parents=True,exist_ok=True);marker.touch();o={'enabled':False}
elif a.cmd=='status':
 rows,r=library();o={'enabled':not disabled(backstage),'volume':'The Director’s Doctrine','knowledge':len(rows),'rules':len(r['core_rules'])+len(r['topic_rules']),'model_training':False}
elif a.cmd=='search':o=search(a.query,a.category)
elif a.cmd=='preview':o=teaching(backstage,a.stage,query=a.query)
else:
 rows=json.loads((DATA/'alphonse_examinations.json').read_text('utf8'))['questions'];rows=[r for r in rows if not a.category or r['category']==a.category]
 if not 1<=a.number<=len(rows):raise SystemExit('No such question')
 o=dict(rows[a.number-1])
 if not a.answer:
  for k in ('answer','explanation'):o.pop(k,None)
print(json.dumps(o,ensure_ascii=False,indent=2))
