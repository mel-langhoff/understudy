import argparse
import importlib.metadata
import json
import sqlite3
from pathlib import Path
from . import MODEL, MODEL_VERSION, corpus, diagnostics, home, installed, rank, setup, source, search_volumes, seeing_enabled

p=argparse.ArgumentParser(description="Alphonse — The Art of Knowing")
p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
sub=p.add_subparsers(dest="cmd",required=True)
for name in ("status","setup","last","enable","disable","enable-seeing","disable-seeing"):
    sub.add_parser(name)
s=sub.add_parser("search");s.add_argument("query");s.add_argument("--volume",choices=("doctrine","playbook","command","seeing"));s.add_argument("--keyword-only",action="store_true")
s=sub.add_parser("preview");s.add_argument("stage",choices=("inventory","review","chat"));s.add_argument("--query",default="");s.add_argument("--material",default="general")
a=p.parse_args();backstage=a.root/"backstage";directory=home(backstage)
if a.cmd=="setup":
    print("Preparing CPU embeddings. Initial setup may download the model; subsequent retrieval is local.")
    out={"cached_lessons":setup(backstage),"ready":True}
elif a.cmd in ("enable-seeing","disable-seeing"):
    directory.mkdir(parents=True,exist_ok=True);marker=directory/"seeing-disabled"
    if a.cmd=="disable-seeing":marker.touch()
    else:marker.unlink(missing_ok=True)
    out={"seeing_enabled":seeing_enabled(backstage)}
elif a.cmd in ("enable","disable"):
    directory.mkdir(parents=True,exist_ok=True);marker=directory/"disabled"
    if a.cmd=="disable":marker.touch()
    else:marker.unlink(missing_ok=True)
    out={"enabled":a.cmd=="enable"}
elif a.cmd=="status":
    try:version=importlib.metadata.version("fastembed")
    except importlib.metadata.PackageNotFoundError:version=None
    count=0
    if (directory/"vectors.sqlite3").exists():
        with sqlite3.connect(directory/"vectors.sqlite3") as db:
            count=db.execute("SELECT count(*) FROM embeds").fetchone()[0]
    out={"model":MODEL,"required_fastembed":MODEL_VERSION,"installed_fastembed":version,"model_prepared":(directory/"model-ready").is_file(),"enabled":not (directory/"disabled").exists(),"volumes":{v:{"eligible_lessons":len(corpus(v)),"hooked":hasattr(source(v),"_knowing_original"),"enabled":not source(v).disabled(backstage)} for v in installed()},"seeing":{"eligible_lessons":len(corpus("seeing")),"automatic_via_doctrine":("doctrine" in installed() and hasattr(source("doctrine"),"_knowing_original") and not source("doctrine").disabled(backstage) and seeing_enabled(backstage) and not (directory/"disabled").exists()),"enabled":seeing_enabled(backstage)},"cached_vectors":count,"gpu_used":False}
elif a.cmd=="last":
    out=diagnostics(backstage)
elif a.cmd=="search":
    docs=[d for v in search_volumes(backstage) if (not a.volume or a.volume==v) for d in corpus(v)]
    results,meta=rank(backstage,a.query,docs,semantic=not a.keyword_only)
    out={**meta,"results":[{"volume":r.volume,"title":r.title,**r.entry(),**s} for r,s in results[:10]]}
else:
    out={}
    for v in installed():
        mod=source(v);fn=mod.teaching if v=="doctrine" else mod.lessons
        out[v]=fn(backstage,a.stage,{"material":a.material},query=a.query)
print(json.dumps(out,ensure_ascii=False,indent=2))
