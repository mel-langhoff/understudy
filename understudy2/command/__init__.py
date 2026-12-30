"""Local Volume IV educational retrieval, never tool authorization."""
import json,re,functools
from pathlib import Path
DATA=Path(__file__).parent/'data'
@functools.lru_cache(maxsize=1)
def library():
    return tuple(json.loads(l) for l in (DATA/'alphonse_command_knowledge.jsonl').read_text('utf8').splitlines() if l.strip())
def disabled(backstage):return (Path(backstage)/'output/director-command/disabled').exists()
def words(s):return set(re.findall(r'[a-z0-9]+',s.lower()))-set('a an the of in to and for is it with'.split())
def search(query):
    q=words(query)
    return sorted(library(),key=lambda r:(-len(q&words(r['title']+' '+ ' '.join(r['keywords']))),r['pdf_page']))[:5] if q else []
def lessons(backstage,stage,context=None,query='',budget=900):
    if disabled(backstage):return []
    q={'inventory':'prompt concise source identity protected observations', 'review':'correction binary proof diagnosis verification', 'chat':query}[stage]
    result=[]
    for r in search(q):
        text=r['text'].partition('Principle: ')[2].split(' Worked example')[0].split(' Director intervention:')[0]
        if not text:continue
        entry={'id':r['id'],'page':r['pdf_page'],'advice':text}
        if len(json.dumps(result+[entry],ensure_ascii=False))<=budget:result.append(entry)
        if len(result)==3:break
    return result


# Art of Knowing 1.0: reversible retrieval adapter.
_knowing_original = lessons
def lessons(backstage,stage,context=None,query='',budget=900):
    try:
        from ..knowing import retrieve
    except ImportError:
        return _knowing_original(backstage,stage,context,query,budget)
    return retrieve('command',_knowing_original,backstage,stage,context,query,budget)
