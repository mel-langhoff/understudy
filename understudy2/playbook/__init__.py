"""Executive Playbook: local educational retrieval; no action execution."""
import functools,json,re
from pathlib import Path
DATA=Path(__file__).parent/'data'
STOP=set('the a an of in and to for is it with or can how do i my what this that should use alphonse director understudy art'.split())
def tokens(s):
    return set(re.findall(r'[a-z0-9]+',str(s).lower()))-STOP
@functools.lru_cache(maxsize=1)
def library():
    return tuple(json.loads(line) for line in (DATA/'executive_knowledge.jsonl').read_text('utf8').splitlines() if line.strip())
def disabled(backstage):
    return (Path(backstage)/'output/director-playbook/disabled').is_file()
def rank(q,rows):
    q=tokens(q)
    def key(r):
        score=8*len(q&tokens(r['title']))+len(q&tokens(r['retrieval_text']))
        return (-score,r['page'])
    return sorted(rows,key=key)
def search(query,limit=5):
    return rank(query,[r for r in library() if tokens(query)&tokens(r['retrieval_text'])])[:limit]
def lessons(backstage,stage,context=None,query='',budget=1000):
    """Only general educational principles; no hypothetical scenarios or executable contracts."""
    if disabled(backstage):return []
    if stage not in ('inventory','review','chat'):raise ValueError('Unknown stage')
    context=context or {};rows=library();by_page={r['page']:r for r in rows}
    if stage=='inventory':
        selected=[by_page[n] for n in (6,11,89)]
    elif stage=='review':
        facts=' '.join(str(i.get('fact',''))+' '+str(i.get('region','')) for i in context.get('items',[]))
        pool=[r for r in rows if 87<=r['page']<=98]
        selected=[by_page[100],*rank(facts+' likeness detail missing objects binary proof',pool)]
    else:
        if not tokens(query):return []
        pool=[r for r in rows if (1<=r['page']<=20 or 86<=r['page']<=130) and tokens(query)&tokens(r['title']+' '+r['retrieval_text'])]
        selected=rank(query,pool)
    result=[]
    for r in selected:
        parts=dict(r['content'])
        # Never send worked examples or contract/parameter instructions to model.
        value=parts.get('Executive principle')
        if not value:continue
        entry={'id':r['id'],'page':r['page'],'advice':value}
        if len(json.dumps(result+[entry],ensure_ascii=False))<=budget:result.append(entry)
        if len(result)>=3:break
    return result


# Art of Knowing 1.0: reversible retrieval adapter.
_knowing_original = lessons
def lessons(backstage,stage,context=None,query='',budget=1000):
    try:
        from ..knowing import retrieve
    except ImportError:
        return _knowing_original(backstage,stage,context,query,budget)
    return retrieve('playbook',_knowing_original,backstage,stage,context,query,budget)
