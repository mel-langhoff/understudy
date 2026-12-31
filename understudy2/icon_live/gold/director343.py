"""34.3: explicit local ratings and material-specific recipe recommendations."""
from .director342 import Session as Prior
from .director341 import old
from .proofs341 import metrics
import json,sqlite3
from pathlib import Path

RECIPES=("Original","Bold","Balanced","Detailed")
def database(backstage):
    p=Path(backstage)/"output/icon-director-preferences/ratings.sqlite3"
    p.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(p,timeout=5)
    db.execute("""CREATE TABLE IF NOT EXISTS ratings(
      source TEXT NOT NULL, raw TEXT NOT NULL, proof TEXT NOT NULL, material TEXT NOT NULL,
      mode TEXT NOT NULL, threshold INTEGER NOT NULL, region TEXT NOT NULL, rating INTEGER NOT NULL,
      comment TEXT NOT NULL, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY(source,raw,proof,material,mode,threshold,region))""")
    return db

def remember(backstage,source,raw,proof,material,mode,threshold,region,rating,comment):
    if mode not in RECIPES or rating not in (-1,1) or not 1<=threshold<=254 or len(comment)>500:raise ValueError("Invalid rating.")
    from contextlib import closing
    with closing(database(backstage)) as db,db:
        db.execute("INSERT INTO ratings(source,raw,proof,material,mode,threshold,region,rating,comment) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(source,raw,proof,material,mode,threshold,region) DO UPDATE SET rating=excluded.rating,comment=excluded.comment,updated=CURRENT_TIMESTAMP",
            (source,raw,proof,material,mode,threshold,json.dumps(region),rating,comment))
def recommendations(backstage,material):
    from contextlib import closing
    with closing(database(backstage)) as db:
        # One vote per source and recipe so repeated variants do not overwhelm history.
        rows=db.execute("""SELECT mode,COUNT(*),SUM(vote>0),SUM(vote<0) FROM
        (SELECT source,mode,AVG(rating) vote FROM ratings WHERE material=? AND region='null' GROUP BY source,mode)
        GROUP BY mode""",(material,)).fetchall()
    result=[dict(mode=m,photos=n,liked=pos,rejected=neg,score=(pos+1)/(n+2)) for m,n,pos,neg in rows if m in RECIPES]
    return sorted(result,key=lambda r:(-r["score"],-r["photos"],r["mode"]))
class Session(Prior):
    version="34.3"
    def rate(self,variant,threshold,rating,comment):
        self.verify_pixels(variant)
        proof=self.proof(variant,threshold)
        remember(self.backstage,self.data["source_sha256"],self.hashes[variant],old.hashes(proof),self.material,self.proof_mode,threshold,self.region,rating,comment)
        self.data.setdefault("ratings",[]).append(dict(variant=variant,mode=self.proof_mode,threshold=threshold,region=self.region,rating=rating,comment=comment,proof=old.hashes(proof)))
        self.save()
        from ...auditor import memory as _performance
        _performance.safe(self,_performance.after_rating,variant,threshold,rating,comment,old.hashes(proof))
        return recommendations(self.backstage,self.material)
