"""Volume I — independently installed local teaching library."""
import functools,json,re
from pathlib import Path
DATA=Path(__file__).parent/'data'
STOP={'the','of','and','for','in','a','an','to','with','when','addressing','relevant','authorized','project','understudy','alphonse','director','is','it','this','how','do','i','can','what','my','style','art','artistic','image','source'}
def tokens(s):return set(re.findall(r'[a-z0-9]+',str(s).lower()))-STOP
@functools.lru_cache(maxsize=1)
def library():
    rows=[json.loads(x) for x in (DATA/'alphonse_knowledge.jsonl').read_text('utf8').splitlines() if x.strip()]
    rules=json.loads((DATA/'alphonse_artistic_rules.json').read_text('utf8'))
    return rows,rules
def disabled(backstage):return (Path(backstage)/'output/director-doctrine/disabled').is_file()
def search(query,category=None,limit=5):
    q=tokens(query);rows,_=library();rank=[]
    for r in rows:
        if category and r['category']!=category:continue
        score=5*len(q&tokens(r['title']))+3*len(q&tokens(' '.join(r['keywords'])))+len(q&tokens(r['text']))
        if score:rank.append((score,r))
    return [r for _,r in sorted(rank,key=lambda t:(-t[0],t[1]['id']))[:limit]]
def teaching(backstage,stage,ctx=None,query='',budget=1700):
    """Bounded advice only. No casebook/example subjects in automatic context."""
    if disabled(backstage):return []
    ctx=ctx or {};_,rules=library()
    rows=rules['topic_rules'];core={r['id']:r for r in rules['core_rules']}
    out=[];used=set();length=0
    def add(r,text):
        nonlocal length
        if r['id'] in used:return
        entry={'id':r['id'],'page':r.get('pdf_page'),'advice':text}
        n=len(json.dumps(entry,ensure_ascii=False))
        if length+n>budget:return
        out.append(entry);used.add(r['id']);length+=n
    if stage in ('inventory','review'):
        for id in ('CORE-01','CORE-02'):add(core[id],core[id]['action'])
        if stage=='inventory':
            hints='contour selection shape economy organic forms highlights'
            cats={'icon','art_direction','portrait'}
        else:
            hints='critique evidence binary shadow coherence'
            cats={'quality_assurance','icon'}
        q=tokens(hints)
        # Only approved source facts can influence subject-specific retrieval.
        if stage=='review':
            for item in ctx.get('items',[]):q|=tokens(item.get('fact','')+' '+item.get('region',''))
    else:
        cats=None;q=tokens(query)
        if not q:return []
    ranked=[]
    for r in rows:
        if cats and r['category'] not in cats:continue
        # A scoped topic rule is safer and more compact than an entire textbook page.
        score=6*len(q&tokens(r['condition']))+3*len(q&tokens(' '.join(r.get('keywords',[]))))+len(q&tokens(r['principle']))
        if score:ranked.append((score,r))
    for _,r in sorted(ranked,key=lambda t:(-t[0],t[1]['id'])):
        add(r,r['principle']+' '+r['action'])
        if len(out)>=5:break
    return out


# Art of Knowing 1.0: reversible retrieval adapter.
_knowing_original = teaching
def teaching(backstage,stage,ctx=None,query='',budget=1700):
    try:
        from ..knowing import retrieve
    except ImportError:
        return _knowing_original(backstage,stage,ctx,query,budget)
    return retrieve('doctrine',_knowing_original,backstage,stage,ctx,query,budget)
