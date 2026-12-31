"""Professor 2.0: evidence-to-experiment coaching, not model training."""
from pathlib import Path
from contextlib import contextmanager
from dataclasses import replace
from collections import Counter
import hashlib,json,logging,re,sqlite3,unicodedata
from .. import knowing as k, librarian as lib
from ..auditor import memory as aud
VERSION="2.0"
LOG=logging.getLogger(__name__)
DISCIPLINES=("icon","art-nouveau","glass","visual","command","management","personal","reference")
# Title suggestions are deliberately conservative. Users may override them.
HINTS={
 "management":("how to win friends","influence people","checklist manifesto","high output management","thinking in systems","the goal","art of war"),
 "visual":("drawing the head","figure drawing","constructive anatomy","right side of the brain","practice and science of drawing","elements of drawing","ways of seeing","understanding comics","computer vision","grammar of ornament","composition"),
 "command":("prompt engineering","diffusion models","deep learning","machine learning systems","pragmatic programmer","clean code","design patterns"),
 "personal":("becquer","rimas","poetry","don quijote","little prince","picture of dorian gray","book of tea","pride and prejudice","walden","meditations"),
}
def norm(text):
    return re.sub(r"[^a-z0-9]+"," ",unicodedata.normalize("NFKD",str(text).casefold()).encode("ascii","ignore").decode()).strip()
def auto_discipline(title,topic):
    if topic in DISCIPLINES:return topic
    s=norm(title)
    for discipline,patterns in HINTS.items():
        if any(re.search(r"\b"+re.escape(p)+r"\b",s) for p in patterns):return discipline
    return "reference"
def home(backstage):return Path(backstage)/"output"/"director-professor"
def disabled(backstage):return (home(backstage)/"disabled").exists()
def encode(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def digest(x):return hashlib.sha256(encode(x).encode()).hexdigest()
@contextmanager
def db(backstage):
    p=home(backstage);p.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(p/"professor.sqlite3",timeout=10);c.row_factory=sqlite3.Row
    try:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS disciplines(book_id TEXT PRIMARY KEY,discipline TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY,audit_id INTEGER NOT NULL,source TEXT NOT NULL,plan TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS evaluations(plan_id TEXT NOT NULL,candidate_id INTEGER NOT NULL,report TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(plan_id,candidate_id));
        """)
        with c:yield c
    finally:c.close()
def overrides(backstage):
    if not (home(backstage)/"professor.sqlite3").exists():return {}
    with db(backstage) as c:return dict(c.execute("SELECT book_id,discipline FROM disciplines").fetchall())
def catalog(backstage):
    custom=overrides(backstage)
    return [{"id":r["id"],"title":r["title"],"enabled":bool(r["enabled"]),"study_passages":r["study_passages"],
             "discipline":custom.get(r["id"],auto_discipline(r["title"],r["topic"])),
             "classification":"artist assigned" if r["id"] in custom else "title heuristic"} for r in lib.books(backstage)]
def assign(backstage,book,discipline):
    if discipline not in (*DISCIPLINES,"auto"):raise ValueError("Unknown discipline")
    bid=lib.resolve_book(backstage,book)
    with db(backstage) as c:
        if discipline=="auto":c.execute("DELETE FROM disciplines WHERE book_id=?",(bid,))
        else:c.execute("INSERT OR REPLACE INTO disciplines VALUES(?,?)",(bid,discipline))
    return next(r for r in catalog(backstage) if r["id"]==bid)

# First consult distinct fields, then use an explicitly authored bounded action.
# These are hypotheses, not instructions extracted verbatim from books.
CHANNELS={
 "art":("doctrine","seeing"),
 "execution":("command","playbook"),
 "management":(),
}
GROUPS={
 "art":{"icon","visual","glass"},
 "execution":{"command"},
 "management":{"management"},
}
CUES={
 "raw_geometry":{"art":"likeness landmark spacing anatomy silhouette pose proportions geometry source fidelity",
                 "execution":"source fidelity denoise reference conditioning preserve geometry controlled comparison",
                 "management":"specific feedback clear correction expectations control change"},
 "raw_shading":{"art":"tonal mass white openings negative space shadow planes light fabric transparent glass",
                "execution":"prompt priority precise direction selective shadows control correction",
                "management":"constructive feedback specific expectations improvement"},
 "raw_missing":{"art":"source inventory occlusion object silhouette visible feature identity",
                "execution":"missing details prompt priority verify source facts corrective instruction",
                "management":"specific feedback clear expectations improve"},
 "binary_loss":{"art":"binary proof white openings line survival threshold negative space engravable scale",
                "execution":"proof threshold compare raw binary loss verification",
                "management":"checklist inspection quality control"},
}
def sources(backstage,query,discipline=None,style="icon",limit=3):
    """Manual library study. Use only trimmed enabled passages, no model calls."""
    if disabled(backstage) or (k.home(backstage)/"disabled").exists():return []
    rows,_=lib.runtime_catalog(backstage,style=None if discipline else style)
    table={r["id"]:r for r in catalog(backstage)}
    docs=[];meta={}
    for r in rows:
        info=table.get(r["book_id"])
        if not info or not info["enabled"]:continue
        d=info["discipline"]
        if discipline and d!=discipline:continue
        if not discipline and d not in GROUPS["art"]|GROUPS["execution"]|GROUPS["management"]:continue
        item=replace(lib.lesson(r),advice=r["study_excerpt"])
        docs.append(item);meta[item.id]=(r,d)
    ranked,_=k.rank(backstage,query,docs,semantic=False)
    return [receipt(doc,signals,meta[doc.id]) for doc,signals in ranked[:limit]]
def receipt(doc,signals,info=None):
    r,d=info if info else ({},doc.volume)
    text=doc.advice
    return {"id":doc.id,"page":doc.page,"title":doc.title,"volume":doc.volume,
            "discipline":d,"book_id":r.get("book_id"),"passage_type":r.get("passage_type","built-in"),
            "matched_excerpt":text[:420],"passage_sha256":digest(text),
            "keyword_rank":signals.get("keyword_rank"),"interpretation":"Retrieved reference; relevance is provisional, not a verified instruction."}
def consult(backstage,stage,row,material):
    if disabled(backstage) or (k.home(backstage)/"disabled").exists():return []
    volumes=k.search_volumes(backstage)
    if "doctrine" not in volumes:return []
    table={r["id"]:r for r in catalog(backstage)}
    rows,_=lib.runtime_catalog(backstage,style="icon")
    imported=[]
    for r in rows:
        info=table.get(r["book_id"])
        if info and info["enabled"] and info["discipline"]!="art-nouveau":
            imported.append((replace(lib.lesson(r),advice=r["study_excerpt"]),(r,info["discipline"])))
    out=[];seen=set()
    for group,query in CUES[stage].items():
        # Management is an analogy only; never passed into the generation prompt.
        docs=[d for v in CHANNELS[group] if v in volumes for d in k.corpus(v)]
        info={d.id:r for d,r in imported if r[1] in GROUPS[group]}
        docs += [d for d,r in imported if d.id in info]
        query += " "+str(row.get("region",""))+" "+material if group=="art" else ""
        ranked,_=k.rank(backstage,query,docs,semantic=False)
        # Keep at most one built-in and one imported per field; different books
        # are useful, but a lexical match is not proof of an actionable principle.
        for kind in ("builtin","imported"):
            hit=next(((d,s) for d,s in ranked if (d.id in info)==(kind=="imported") and d.id not in seen),None)
            if hit:
                d,s=hit;seen.add(d.id);out.append({**receipt(d,s,info.get(d.id)),"role":group,"application":"Management analogy only" if group=="management" else "Context for authored correction policy"})
    return out[:5]
def get_audit(backstage,audit_id):
    if not aud.location(backstage).exists():raise ValueError("No Auditor memory yet. Generate and audit a take.")
    with aud.db(backstage) as c:
        r=c.execute("""SELECT a.*,r.source,r.material,r.model,r.profile,r.settings,r.prompt,r.directed,r.reused,r.verified,r.raw AS original_raw
           FROM audits a JOIN runs r ON r.id=a.run_id WHERE a.id=?""",(audit_id,)).fetchone()
        if not r:raise ValueError("Audit ID not found")
        return dict(r,report=json.loads(r["report"]),region=json.loads(r["region"]),settings=json.loads(r["settings"]),model=json.loads(r["model"]))
def eligible(a):
    return (a["verified"]==1 and a["directed"]==1 and a["reused"]==0 and a["variant"]=="original"
            and a["region"] is None and a["raw"]==a["original_raw"] and a["report"].get("uncertainty_level")=="low")
def known_rows(a):
    rows=a["report"].get("auditor",{}).get("rows",[])
    counts=Counter(x.get("item") for x in rows)
    return [x for x in rows if counts[x.get("item")]==1 and type(x.get("item")) is int and x.get("confidence")=="high"
            and x.get("scope")=="directed" and x.get("status") in ("pass","partial","fail")
            and x.get("raw") in ("pass","partial","fail") and x.get("proof") in ("pass","partial","fail")
            and isinstance(x.get("evidence"),str) and x["evidence"].strip()]
def choose(a,row):
    profile=a["profile"];stage=row["cause"]
    if stage=="binary_loss":
        # One threshold change, not an assumption about the correct direction.
        t=a["threshold"];target=t+5 if t<=249 else t-5
        return {"control":"threshold","target":target,"profile":profile,"action":f"Compare the current proof with threshold {target}, preserving the raw image and proof mode. No FLUX rerun."}
    if stage=="raw_geometry":
        target={"original":"fidelity","focus":"combined"}.get(profile)
        if target and a["settings"].get("denoise",0)>.78:
            return {"control":"denoise","target":.78,"profile":target,"action":"Test the proposed Stagehand profile with the same seed, prompt, checkpoint and other sampler settings; only denoise changes."}
    if stage in ("raw_shading","raw_missing"):
        target={"original":"focus","fidelity":"combined"}.get(profile)
        # Stagehand currently has explicit controlled clauses only for these regions.
        if target and row["region"] in ("facial hair","clothing","object"):
            return {"control":"prompt","target":"Stagehand priority clause only","profile":target,
                    "action":"Preview the proposed Stagehand profile. Only proceed if it adds a compatible source-supported priority and leaves every other prompt clause and sampler setting unchanged."}
    return {"control":"manual","target":None,"profile":profile,"action":"Inspect the source and approved inventory manually. No safe single-control Stagehand experiment was identified."}
def plan(backstage,audit_id):
    a=get_audit(backstage,audit_id)
    base={"version":VERSION,"audit_id":audit_id,"run_id":a["run_id"],"source":a["source"],"before_raw":a["raw"],"before_proof":a["proof"],
          "profile":a["profile"],"status":"manual_review","automatic_generation":False,"control":"manual","references":[],
          "reason":"Only verified, fresh, directed, whole-frame original audits with low uncertainty are eligible."}
    if disabled(backstage) or (k.home(backstage)/"disabled").exists():
        base["reason"]="Professor or Knowing disabled.";return base
    targets=[r for r in known_rows(a) if r.get("status") in ("fail","partial") and r.get("cause") in CUES
             and ((r["cause"]=="binary_loss" and r["raw"]=="pass" and r["proof"] in ("partial","fail"))
             or (r["cause"]!="binary_loss" and r["raw"] in ("partial","fail")))]
    artist_targets=[r for r in targets if r.get("assessment_origin")=="artist"]
    if artist_targets:targets=artist_targets
    if eligible(a) and not targets:
        base["reason"]="No confirmed actionable discrepancy; inspect unresolved features or use Artist correction. An AI pass is not artist approval."
    if eligible(a) and targets:
        # More severe first; proof-only before any unnecessary GPU rerun.
        row=min(targets,key=lambda x:(x["cause"]!="binary_loss",x["status"]!="fail",x["item"]))
        action=choose(a,row)
        base.update(action,issue={"item":row["item"],"region":row["region"],"fact":row.get("fact"),"cause":row["cause"],
                                  "evidence":row["evidence"],"raw":row["raw"],"proof":row["proof"],"origin":row.get("assessment_origin","provisional_ai")},
                    status="proposed" if action["control"]!="manual" else "manual_review",
                    references=consult(backstage,row["cause"],row,a["material"]),
                    reason="Controlled correction hypothesis; references are supporting context, not proof or copied instructions.",
                    verification="Re-audit the same feature on the same source and compare all other assessed features. Record explicit artist ratings for both proofs.")
    if base["status"]=="proposed":
        settings=dict(a["settings"]);settings.pop("seed",None)
        matches=[r for r in lessons(backstage) if r["stage"]==base["issue"]["cause"] and r["control"]==base["control"]
                 and r["profile"]==base["profile"] and r["model"]==a["model"] and r["settings"]==settings
                 and r["material"]==a["material"] and r["proof_mode"]==a["mode"]
                 and r["baseline_threshold"]==a["threshold"] and r["target"]==base["target"]]
        base["experience"]=matches
        if matches and matches[0]["rejected"]:
            base["reason"]+=" Prior comparable settings produced rejected outcomes; review those precedents before retrying."
    base["id"]=digest(base)
    with db(backstage) as c:c.execute("INSERT OR IGNORE INTO plans(id,audit_id,source,plan) VALUES(?,?,?,?)",(base["id"],audit_id,a["source"],encode(base)))
    return base
def get_plan(backstage,ident):
    with db(backstage) as c:
        rows=c.execute("SELECT plan FROM plans WHERE id LIKE ?",(ident+"%",)).fetchall()
        if len(rows)!=1 or not ident or not re.fullmatch(r"[0-9a-f]+",ident):raise ValueError("Plan not found or ambiguous")
        return json.loads(rows[0]["plan"])
def latest(backstage,limit=10):
    if not (home(backstage)/"professor.sqlite3").exists():return []
    with db(backstage) as c:return [json.loads(r[0]) for r in c.execute("SELECT plan FROM plans ORDER BY rowid DESC LIMIT ?",(max(1,min(100,limit)),))]

def rating(backstage,a):
    with aud.db(backstage) as c:
        r=c.execute("""SELECT rating FROM ratings WHERE run_id=? AND raw=? AND proof=? AND variant=? AND mode=? AND threshold=? AND region=?""",
          (a["run_id"],a["raw"],a["proof"],a["variant"],a["mode"],a["threshold"],aud.encode(a["region"]))).fetchone()
        return r[0] if r else None
def prompt_only(before,after):
    # Exactly the additive Stagehand format, never a rewritten inventory.
    marker=" Priority rendering requirements: "
    if marker in before or after.count(marker)!=1:return False
    start,rest=after.split(marker,1)
    anchor=" Source fidelity: "
    if anchor in before:
        if anchor not in rest:return False
        addition,end=rest.split(anchor,1)
        return bool(addition.strip()) and start+anchor+end==before
    return bool(rest.strip()) and start==before
def comparison(p,b,a):
    if not eligible(b) or not eligible(a):return "Both audits must be verified, directed, fresh, low-uncertainty original whole-frame proofs."
    if a["source"]!=b["source"] or a["model"]!=b["model"] or a["material"]!=b["material"] or a["mode"]!=b["mode"]:
        return "Source, model, material or proof mode changed."
    if a["proof"]==b["proof"]:return "Candidate proof is unchanged."
    if a["profile"]!=p["profile"]:return "Candidate is not the proposed Stagehand profile."
    changed={key for key in set(a["settings"])|set(b["settings"]) if a["settings"].get(key)!=b["settings"].get(key)}
    control=p["control"]
    if control=="threshold":
        ok=(not changed and a["run_id"]==b["run_id"] and a["raw"]==b["raw"] and a["prompt"]==b["prompt"] and a["threshold"]==p["target"])
    elif control=="denoise":
        ok=(changed=={"denoise"} and a["settings"].get("denoise")==p["target"] and a["prompt"]==b["prompt"] and a["threshold"]==b["threshold"] and a["raw"]!=b["raw"])
    elif control=="prompt":
        ok=(not changed and a["threshold"]==b["threshold"] and a["raw"]!=b["raw"] and prompt_only(b["prompt"],a["prompt"]))
    else:ok=False
    return None if ok else "Actual controls differ from the proposed single-control experiment."
def assess(backstage,plan_id,candidate_id,*,persist=True):
    p=get_plan(backstage,plan_id)
    b=get_audit(backstage,p["audit_id"]);a=get_audit(backstage,candidate_id)
    reason=comparison(p,b,a) if p["status"]=="proposed" else "No comparable experiment was proposed."
    report={"plan_id":p["id"],"before_audit":p["audit_id"],"candidate_audit":candidate_id,
            "source":b["source"],"material":b["material"],"control":p["control"],"stage":p.get("issue",{}).get("cause"),
            "profile":p["profile"],"model":b["model"],"settings":b["settings"],"proof_mode":b["mode"],"baseline_threshold":b["threshold"],"target":p.get("target"),"status":"not_comparable","reason":reason}
    if reason:return report
    old={x["item"]:x for x in known_rows(b)};new={x["item"]:x for x in known_rows(a)}
    item=p["issue"]["item"]
    ratings_before=rating(backstage,b);ratings_after=rating(backstage,a)
    report.update(before_rating=ratings_before,after_rating=ratings_after)
    if not old or not old.keys()<=new.keys() or item not in old or any((x["region"],x.get("fact"))!=(new[i]["region"],new[i].get("fact")) for i,x in old.items()):
        report.update(status="unresolved",reason="The same assessed source facts and complete comparable feature coverage are required.")
        return report
    rank={"fail":0,"partial":1,"pass":2}
    target="proof" if p["control"]=="threshold" else "raw"
    # No assessed feature can worsen, including raw features lost in proof.
    regressions=[i for i,x in old.items() if any(rank[new[i][f]]<rank[x[f]] for f in ("raw","proof"))]
    improved=rank[new[item][target]]>rank[old[item][target]]
    report.update(regressions=regressions,target_improved=improved)
    if ratings_before is None or ratings_after is None:
        report.update(status="unresolved",reason="Rate both exact proofs in Understudy before recording the result.")
        return report
    if regressions or ratings_after==-1:
        report.update(status="rejected",reason="Artist rejected the candidate or an assessed feature regressed.")
    elif improved and ratings_after==1:
        report.update(status="supported",reason="Artist liked the candidate, targeted feature improved, and no comparable assessed feature regressed. Provisional evidence, not causal proof.")
    else:report.update(status="inconclusive",reason="Artist approval alone does not establish improvement of the targeted feature.")
    if persist:
        with db(backstage) as c:c.execute("INSERT OR REPLACE INTO evaluations(plan_id,candidate_id,report) VALUES(?,?,?)",(p["id"],candidate_id,encode(report)))
    return report
def experience(backstage,limit=100):
    """Re-check stored comparisons against current ratings; no stale approval."""
    if not (home(backstage)/"professor.sqlite3").exists():return []
    with db(backstage) as c:
        pairs=[tuple(x) for x in c.execute("SELECT plan_id,candidate_id FROM evaluations ORDER BY rowid DESC LIMIT ?",(max(1,min(200,limit)),))]
    # A read of experience revalidates receipts without treating repeated runs as
    # independent learning. Invalid/retracted ratings are omitted.
    result=[]
    for p,a in pairs:
        report=assess(backstage,p,a,persist=False)
        if report["status"] in ("supported","rejected","inconclusive"):result.append(report)
    return result
def lessons(backstage):
    groups={}
    for r in experience(backstage):
        # Avoid aggregating settings, models, source repeats or different proof recipes.
        settings=dict(r["settings"]);settings.pop("seed",None)
        key=encode([r["stage"],r["control"],r["profile"],r["model"],settings,r["material"],r["proof_mode"],r["baseline_threshold"],r["target"]])
        g=groups.setdefault(key,{"stage":r["stage"],"control":r["control"],"profile":r["profile"],"model":r["model"],"settings":settings,
                                 "material":r["material"],"proof_mode":r["proof_mode"],"baseline_threshold":r["baseline_threshold"],"target":r["target"],"sources":{}})
        g["sources"].setdefault(r["source"],r["status"])
    out=[]
    for g in groups.values():
        counts=Counter(g.pop("sources").values())
        n=sum(counts.values())
        out.append({**g,"distinct_sources":n,"supported":counts["supported"],"rejected":counts["rejected"],"inconclusive":counts["inconclusive"],
                    "confidence":"preliminary" if n<3 else "observed outcomes; not causal proof"})
    return out
def status(backstage):
    with db(backstage) as c:
        n=c.execute("SELECT count(*) FROM plans").fetchone()[0];e=c.execute("SELECT count(*) FROM evaluations").fetchone()[0]
    return {"version":VERSION,"enabled":not disabled(backstage),"automatic_gpu_jobs":0,"plans":n,"recorded_evaluations":e,"books":catalog(backstage)}
def summary(p):
    if not p:return "Professor: no plan available."
    lines=["Professor 2.0 · "+p["status"].replace("_"," "),p.get("reason","")]
    if p.get("issue"):
        i=p["issue"];lines.append(f'{i["region"]} · {i["cause"]} · {i["evidence"]}')
    if p.get("action"):lines.append(f'{p["action"]}\nSuggested profile: {p["profile"]} · control: {p["control"]}')
    if p.get("references"):
        lines.append("References consulted (provisional keyword matches):")
        for r in p["references"]:lines.append(f'{r["role"]}: {r["title"]} · p. {r["page"]} · {r["id"]}')
    for e in p.get("experience",[]):lines.append(f'Prior comparable outcomes: {e["supported"]} supported / {e["rejected"]} rejected across {e["distinct_sources"]} distinct sources.')
    if p.get("id"):lines.append("Plan ID: "+p["id"][:12])
    return "\n".join(lines)
def safe_after_audit(backstage,audit_id,review):
    if disabled(backstage):return
    try:review["professor"]=plan(backstage,audit_id)
    except Exception as exc:
        LOG.warning("Professor plan unavailable: %s",exc)
        review["professor"]={"status":"manual_review","reason":"Professor could not prepare a plan; existing audit and artwork retained."}
