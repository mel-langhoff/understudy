"""Local deterministic curriculum checks; never load models or write to artist DB."""
import tempfile,time
from pathlib import Path
import numpy as np
from PIL import Image
from .academy import Academy,sha
from .artistry import conflicts,review_conflicts,refinement,lettering
from .benchmark import cases,case

def run(manifest=None):
    checks=[]
    def check(name,fn):
        start=time.monotonic()
        try:
            if not fn():raise ValueError("Expectation not met")
            checks.append({"name":name,"status":"pass","seconds":round(time.monotonic()-start,4)})
        except Exception as exc:
            checks.append({"name":name,"status":"fail","error":str(exc),"seconds":round(time.monotonic()-start,4)})
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);db=Academy(root/"bench.sqlite")
        p=root/"notes.txt";p.write_text("Preserve crown lettering and use white negative space.",encoding="utf8")
        db.ingest(p)
        check("retrieval",lambda:db.retrieve("crown")[0]["title"]=="notes.txt")
        db.rule("Keep soft fur contours","glass","animal","Icon")
        check("scoped_rule",lambda:any(r["body"]=="Keep soft fur contours" for r in db.context("dog","glass","animal","Icon")["rules"]) and not any(r["body"]=="Keep soft fur contours" for r in db.context("dog","wood","animal","Icon")["rules"]))
        check("instruction_conflict",lambda:bool(conflicts("Biggie Smalls","animal")) and bool(review_conflicts("Use light grey tones")))
        im=Image.fromarray(np.tile(np.arange(256,dtype=np.uint8),(100,1)))
        check("binary_refinement",lambda:set(np.unique(refinement(im)))=={0,255})
        check("lettering_outside_region",lambda:np.array_equal(np.asarray(lettering(im,(10,10,100,60),"Banjo"))[:,110:],np.asarray(im)[:,110:]))
        cfg=sha(b"bench")
        for n in range(3):
            for kind,score in (("A",5),("B",2)):db.feedback(sha(str(n).encode()),cfg,kind,score,"",sha(kind.encode()))
        check("paired_preferences",lambda:db.rankings(cfg,["A","B"])[0]["kind"]=="A")
    if manifest is not None:
        try:
            rows=cases(manifest)
            for id in rows:check("manifest:"+id,lambda id=id:bool(case(manifest,id)))
        except Exception as exc:checks.append({"name":"manifest","status":"fail","error":str(exc)})
    return {"schema_version":1,"suite":"director60-curriculum-cpu","inference_executed":False,"checks":checks,"passed":sum(c["status"]=="pass" for c in checks),"failed":sum(c["status"]=="fail" for c in checks)}
