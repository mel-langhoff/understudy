import argparse,json,sys
from pathlib import Path
from . import core,study

def main(argv=None):
    p=argparse.ArgumentParser(description='Alphonse Visual Scholar — no training or model downloads')
    p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2])
    sub=p.add_subparsers(dest='cmd',required=True)
    d=sub.add_parser('discover');d.add_argument('directory',type=Path,nargs='?')
    a=sub.add_parser('index');a.add_argument('dataset',type=Path);a.add_argument('--style',required=True);a.add_argument('--image-only',action='store_true')
    sub.add_parser('refresh');sub.add_parser('status')
    a=sub.add_parser('search');a.add_argument('--style',required=True);a.add_argument('--subject',default='');a.add_argument('--query',default='');a.add_argument('--limit',type=int,default=10)
    a=sub.add_parser('study');a.add_argument('id')
    a=sub.add_parser('rate');a.add_argument('id');a.add_argument('rating',type=int);a.add_argument('--note',default='')
    a=sub.add_parser('approve');a.add_argument('lesson',type=int);a.add_argument('principle')
    a=sub.add_parser('lessons');a.add_argument('--style',required=True);a.add_argument('--subject',default='portrait')
    sub.add_parser('drafts')
    args=p.parse_args(argv);root=args.root.resolve()
    try:
        if args.cmd=='discover':
            base=(args.directory or root.parent).resolve()
            result=[]
            # Directory names are suggestions only; no broad disk crawling.
            for x in sorted(base.iterdir()):
                if any(s in x.name.lower() for s in ('rehearsal','dataset','training','icon','babies','backstage')):
                    result.append(str(x))
        else:
            with core.connect(core.data_path(root)) as db:
                if args.cmd=='index':result=core.index(db,args.dataset,args.style,args.image_only)
                elif args.cmd=='refresh':result=[core.index(db,Path(r['path']),r['style'],bool(r['image_only'])) if Path(r['path']).exists() else {'missing':r['path']} for r in db.execute('SELECT * FROM roots').fetchall()]
                elif args.cmd=='status':result={'roots':[dict(x) for x in db.execute('SELECT * FROM roots')],'examples':db.execute('SELECT count(*) FROM examples').fetchone()[0],'lessons':db.execute('SELECT count(*) FROM lessons').fetchone()[0],'approved':db.execute('SELECT count(*) FROM lessons WHERE approved IS NOT NULL').fetchone()[0]}
                elif args.cmd=='search':result=[{k:r[k] for k in ('id','style','subject','caption','kind','rating')} for r in core.search(db,args.style,args.subject,args.query,args.limit)]
                elif args.cmd=='study':result=study.study(db,args.id,root/'backstage',lambda s:print(s,file=sys.stderr))
                elif args.cmd=='rate':core.rate(db,args.id,args.rating,args.note);result={'rated':True}
                elif args.cmd=='approve':core.approve(db,args.lesson,args.principle);result={'approved':True}
                elif args.cmd=='drafts':result=[{**dict(r),'result':json.loads(r['result'])} for r in db.execute('SELECT * FROM lessons ORDER BY id DESC LIMIT 50')]
                else:result=core.lessons(db,args.style,args.subject,30)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except Exception as e:print('Visual Scholar: '+str(e),file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
