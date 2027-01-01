"""Local, auditable performance memory. Artist ratings are separate from AI audits."""
from contextlib import contextmanager
from pathlib import Path
from collections import defaultdict
import hashlib,json,sqlite3,logging
LOG=logging.getLogger(__name__)

def encode(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"))
def digest(x):return hashlib.sha256(encode(x).encode("utf8")).hexdigest()
def location(backstage):return Path(backstage)/"output"/"director-auditor"/"performance.sqlite3"
@contextmanager
def db(backstage):
    p=location(backstage);p.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(p,timeout=10);c.row_factory=sqlite3.Row
    try:
        c.execute("PRAGMA foreign_keys=ON")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,folder TEXT NOT NULL,source TEXT NOT NULL,raw TEXT NOT NULL,material TEXT NOT NULL,
        model TEXT NOT NULL,profile TEXT NOT NULL,settings TEXT NOT NULL,prompt TEXT NOT NULL,directed INTEGER NOT NULL,reused INTEGER NOT NULL,verified INTEGER NOT NULL,
        workflow TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS audits(id INTEGER PRIMARY KEY,run_id TEXT NOT NULL REFERENCES runs(id),raw TEXT NOT NULL,proof TEXT NOT NULL,
        variant TEXT NOT NULL,mode TEXT NOT NULL,threshold INTEGER NOT NULL,region TEXT NOT NULL,report TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(run_id,raw,proof,mode,threshold,region,report));
        CREATE TABLE IF NOT EXISTS ratings(run_id TEXT NOT NULL REFERENCES runs(id),raw TEXT NOT NULL,proof TEXT NOT NULL,variant TEXT NOT NULL,
        mode TEXT NOT NULL,threshold INTEGER NOT NULL,region TEXT NOT NULL,rating INTEGER NOT NULL CHECK(rating IN (-1,1)),comment TEXT NOT NULL,
        updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(run_id,raw,proof,mode,threshold,region));
        """)
        with c:yield c
    finally:c.close()

def capture(backstage,folder,source,raw,material,model,profile,settings,prompt,directed,reused,workflow):
    """One row per take, including unreviewed and reused runs. Never infer rating."""
    folder=str(Path(folder).resolve())
    run=digest([folder,source,raw])
    verified=bool(source and raw and model and all(workflow.get(k) is True for k in
        ("prompt_matches_workflow","sampler_matches_report","checkpoint_nodes_match_report")) and
        workflow.get("source_sha256") and workflow.get("model")==model and
        encode(workflow.get("settings"))==encode(settings) and workflow.get("prompt_sha256")==hashlib.sha256(prompt.encode("utf8")).hexdigest())
    with db(backstage) as c:
        c.execute("""INSERT OR IGNORE INTO runs(id,folder,source,raw,material,model,profile,settings,prompt,directed,reused,verified,workflow)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",(run,folder,source,raw,material,encode(model),profile,encode(settings),prompt,int(directed),int(reused),int(verified),encode(workflow)))
    return run

def capture_session(session):
    """Only call after the existing Director has verified and saved the original raw."""
    from ..stagehand.audit import audit
    settings=dict(session.data["settings"])
    prompt=settings.pop("prompt_text")
    wf=audit(session.folder)
    # Material is a project label (glass, wood, etc.), not a fact about an object.
    return capture(session.backstage,session.folder,session.data["source_sha256"],session.hashes["original"],session.material,
                   session.report["model"],session.data.get("stagehand",{}).get("profile","original"),
                   settings,prompt,session.data.get("directed",False),bool(session.data.get("reused_from")),wf)

def ensure_session(session):
    run=getattr(session,"_auditor_run_id",None)
    if run:return run
    run=capture_session(session);session._auditor_run_id=run
    return run

def remember_audit(backstage,run,review,mode,region):
    with db(backstage) as c:
        c.execute("""INSERT OR IGNORE INTO audits(run_id,raw,proof,variant,mode,threshold,region,report)
            VALUES (?,?,?,?,?,?,?,?)""",(run,review["raw_sha256"],review["proof_sha256"],review["variant"],mode,review["threshold"],encode(region),encode(review)))
        row=c.execute("SELECT id FROM audits WHERE run_id=? AND raw=? AND proof=? AND variant=? AND mode=? AND threshold=? AND region=? AND report=?",
            (run,review["raw_sha256"],review["proof_sha256"],review["variant"],mode,review["threshold"],encode(region),encode(review))).fetchone()
        return row["id"]

def remember_rating(backstage,run,raw,proof,variant,mode,threshold,region,rating,comment):
    if rating not in (-1,1) or not 1<=threshold<=254 or len(comment)>500:raise ValueError("Invalid artist rating")
    with db(backstage) as c:
        c.execute("""INSERT INTO ratings(run_id,raw,proof,variant,mode,threshold,region,rating,comment) VALUES(?,?,?,?,?,?,?,?,?)
            ON CONFLICT(run_id,raw,proof,mode,threshold,region) DO UPDATE SET rating=excluded.rating,comment=excluded.comment,updated=CURRENT_TIMESTAMP""",
            (run,raw,proof,variant,mode,threshold,encode(region),rating,comment))

def after_generation(session):
    return ensure_session(session)

def after_critique(session,review):
    run=ensure_session(session)
    audit_id=remember_audit(session.backstage,run,review,session.proof_mode,session.region)
    try:
        from ..professor import safe_after_audit
        safe_after_audit(session.backstage,audit_id,review)
    except Exception as exc:
        LOG.warning("Professor integration skipped: %s",exc)

def after_rating(session,variant,threshold,rating,comment,proof_hash):
    run=ensure_session(session)
    remember_rating(session.backstage,run,session.hashes[variant],proof_hash,variant,session.proof_mode,threshold,session.region,rating,comment)

def safe(session,fn,*args):
    """A memory I/O failure must never make a verified artwork unusable."""
    try:return fn(session,*args)
    except Exception as exc:
        LOG.warning("Auditor memory not recorded: %s",exc)
        session.data["auditor_warning"]="Memory recording failed ("+type(exc).__name__+"); artwork unchanged."
        return None

def status(backstage):
    if not location(backstage).exists():return {"runs":0,"verified_runs":0,"audits":0,"artist_ratings":0}
    with db(backstage) as c:
        return {"runs":c.execute("SELECT count(*) FROM runs").fetchone()[0],
                "verified_runs":c.execute("SELECT count(*) FROM runs WHERE verified=1").fetchone()[0],
                "audits":c.execute("SELECT count(*) FROM audits").fetchone()[0],
                "artist_ratings":c.execute("SELECT count(*) FROM ratings").fetchone()[0]}

def recent(backstage,limit=20):
    if not location(backstage).exists():return []
    with db(backstage) as c:
        rows=c.execute("""SELECT r.*, (SELECT count(*) FROM audits a WHERE a.run_id=r.id) audits,
          (SELECT count(*) FROM ratings v WHERE v.run_id=r.id) ratings FROM runs r ORDER BY r.created DESC,r.rowid DESC LIMIT ?""",(max(1,min(200,limit)),)).fetchall()
        return [dict(r,settings=json.loads(r["settings"]),model=json.loads(r["model"]),workflow=json.loads(r["workflow"])) for r in rows]

def recent_audits(backstage,limit=10):
    if not location(backstage).exists():return []
    with db(backstage) as c:
        rows=c.execute("""SELECT a.*,r.folder,r.profile,r.material FROM audits a JOIN runs r ON r.id=a.run_id 
          ORDER BY a.id DESC LIMIT ?""",(max(1,min(100,limit)),)).fetchall()
        return [dict(r,report=json.loads(r["report"]),region=json.loads(r["region"])) for r in rows]

def recommend(backstage,material,model=None):
    """Descriptive cohort comparison: one latest rating per distinct source and
    exact settings (except seed), model, profile, material, and proof recipe.
    Only verified, directed, fresh original whole-frame takes. No AI verdict is a vote."""
    if not location(backstage).exists():return []
    with db(backstage) as c:
        rows=c.execute("""SELECT r.source,r.model,r.profile,r.settings,v.mode,v.threshold,v.rating,v.updated,v.rowid vote_id
          FROM runs r JOIN ratings v ON v.run_id=r.id
          WHERE r.material=? AND r.verified=1 AND r.reused=0 AND r.directed=1
          AND v.region='null' AND v.variant='original' AND v.raw=r.raw
          ORDER BY v.updated DESC,v.rowid DESC""",(material,)).fetchall()
    groups=defaultdict(dict);metadata={}
    for row in rows:
        m=json.loads(row["model"])
        if model is not None and m!=model:continue
        settings=json.loads(row["settings"]);settings.pop("seed",None)
        key=encode([m,row["profile"],settings,row["mode"],row["threshold"]])
        groups[key].setdefault(row["source"],row["rating"])
        metadata[key]={"model":m,"profile":row["profile"],"settings":settings,"mode":row["mode"],"threshold":row["threshold"]}
    out=[]
    for key,votes in groups.items():
        n=len(votes);liked=sum(v==1 for v in votes.values())
        out.append(dict(metadata[key],sources=n,liked=liked,rejected=n-liked,
                        score=round((liked+1)/(n+2),4),status="preliminary" if n<3 else "observed preference"))
    return sorted(out,key=lambda x:(-x["score"],-x["sources"],x["profile"]))

def format_memory(backstage,material,model=None):
    s=status(backstage);rows=recommend(backstage,material,model)
    lines=[f'Performance memory: {s["runs"]} takes · {s["audits"]} audits · {s["artist_ratings"]} artist ratings',
           "Observed preferences only; no automatic sampler changes. Different prompts or subjects can confound results."]
    for r in rows[:10]:
        st=r["settings"]
        lines.append(f'{r["profile"]} · {st.get("edge")}px / denoise {st.get("denoise")} / CFG {st.get("cfg")} / strength {st.get("strength")} / {st.get("steps")} steps · {r["mode"]} {r["threshold"]} · {r["liked"]}/{r["sources"]} distinct sources liked ({r["status"]})')
    if not rows:lines.append("No eligible artist ratings yet. Rate original, whole-image proof takes to build experience.")
    return "\n".join(lines)
