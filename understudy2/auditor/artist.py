"""Explicit, evidence-bound artist overrides of a particular audit receipt."""
import copy,json
from .critical import summarize_rows
from . import memory

CAUSES={
 "raw_shading":"Raw tonal mismatch — FLUX made a light form too dark",
 "raw_geometry":"Raw geometry or likeness mismatch",
 "raw_missing":"Raw missing visible source feature",
 "binary_loss":"Raw feature present; proof lost it",
}
ACTIONS={"raw_shading":"Manual redraw needed","raw_geometry":"Manual redraw needed","raw_missing":"Manual redraw needed","binary_loss":"Try CPU proof refinement"}

def override(review,item,cause,evidence,severity="fail"):
    if cause not in CAUSES or severity not in ("partial","fail") or not isinstance(evidence,str) or not 5<=len(evidence.strip())<=500:
        raise ValueError("Select a failure cause and write a specific observation (5–500 characters).")
    result=copy.deepcopy(review);result.pop("professor",None)
    before=result.get("auditor",{});rows=before.get("rows",[])
    matches=[r for r in rows if r["item"]==item]
    if len(matches)!=1 or matches[0]["scope"]!="directed":raise ValueError("Choose an approved directed feature; an omitted or background item is not eligible.")
    if result.get("uncertainty_level")!="low":
        for row in rows:
            if row["item"]!=item and row.get("assessment_origin")!="artist":
                row.update(raw="uncertain",proof="uncertain",status="uncertain",confidence="low",cause="uncertain",
                           evidence="Original overall uncertainty retained; not artist assessed.")
    row=matches[0];previous=copy.deepcopy(row)
    row.update(raw="pass" if cause=="binary_loss" else severity,proof=severity,status=severity,cause=cause,
               confidence="high",evidence=evidence.strip(),assessment_origin="artist")
    result["auditor"]={**before,**summarize_rows(rows),"kind":"artist_corrected_provisional_assessment"}
    result["artist_overrides"]=list(result.get("artist_overrides",[]))+[{"item":item,"cause":cause,"evidence":evidence.strip(),"severity":severity,"previous":previous}]
    result["uncertainty_level"]="low"
    result["uncertainty"]="Artist-confirmed targeted discrepancy; other AI judgments remain provisional."
    result["issues"]=[{"item":r["item"],"region":r["region"],"fact":r["fact"],
                       "stage":r["cause"],"evidence":r["evidence"],"confidence":"high" if r["status"] in ("partial","fail") else "low",
                       "action":ACTIONS.get(r["cause"],"Inspect manually")}
                      for r in rows if r["status"]!="pass" and r["scope"]!="omitted_uncertain"]
    return result

def saved_override(backstage,audit_id,item,cause,evidence,severity="fail"):
    if not memory.location(backstage).exists():raise ValueError("No Auditor memory.")
    with memory.db(backstage) as c:
        row=c.execute("SELECT * FROM audits WHERE id=?",(audit_id,)).fetchone()
        if row is None:raise ValueError("Audit ID not found.")
        row=dict(row)
    report=json.loads(row["report"])
    changed=override(report,item,cause,evidence,severity)
    new_id=memory.remember_audit(backstage,row["run_id"],changed,row["mode"],json.loads(row["region"]))
    if new_id is None:raise ValueError("Professor 2.0 memory integration required.")
    from ..professor import safe_after_audit
    safe_after_audit(backstage,new_id,changed)
    return {"audit_id":new_id,"base_audit_id":audit_id,"artist_override":changed["artist_overrides"][-1],"professor":changed.get("professor"),
            "note":"Original audit and artist ratings unchanged; this is a separate artist-confirmed receipt."}

def session_override(session,variant,threshold,item,cause,evidence,severity="fail"):
    # Existing session verifies pixel receipts and recomputes the current proof.
    from ..icon_live.gold.direction30 import hashes
    session.verify_pixels(variant)
    current=session.review
    if not current or (current["raw_sha256"]!=session.hashes[variant] or current["proof_sha256"]!=hashes(session.proof(variant,threshold))
                       or current["variant"]!=variant or current["threshold"]!=threshold
                       or current.get("mode")!=session.proof_mode or current.get("region")!=session.region):
        raise ValueError("Stale audit: audit the currently viewed proof first.")
    changed=override(current,item,cause,evidence,severity)
    session.review=changed
    session.data.setdefault("reviews",[]).append(changed)
    session.save()
    memory.after_critique(session,changed)
    return changed
