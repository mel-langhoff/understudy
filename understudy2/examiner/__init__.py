"""Two-pass, evidence-bound examination using the existing local vision connector."""
from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import json,re

VERSION="1.0"
GUIDANCE=(
 "SECOND PASS: independently re-examine the attached ORIGINAL photograph. First-pass proposals "
 "are fallible hypotheses, not evidence; confirm, correct or omit them. The retrieved lessons "
 "are techniques only, not facts. Scan the full frame first. Then deliberately inspect "
 "visible identity cues (face shape, eyes, gaze, nose, mouth, expression, hair), posture and "
 "visible hands, clothing folds, each actual accessory and object. Inspect object silhouette, "
 "overlap, interior contents and material boundaries; distinguish a transparent vessel from "
 "eyeglasses, liquid from reflections or glare, and check whether any distinct angular solid "
 "contents are genuinely visible. Do not name ice unless the source supports it. Check visible "
 "lettering character by character; omit uncertain characters and never complete a phrase. "
 "Do not invent hidden features, scene, accessories, fill level, text or counts. "
 "Describe source-supported light/dark relationships, not color instructions for a binary proof. "
 "Combine related facts in a single region row where appropriate to keep the eight-row limit; "
 "prioritize identity, pose and distinctive visible features, especially objects and their contents. "
 "State uncertainty explicitly; mark unsupported or ambiguous items low confidence. "
 "Return the existing inventory JSON schema only: at most eight items, each fact <=140 chars "
 "and each complete instruction <=110 chars. Keep the white background; don't invent scenery. "
 "Do not simply repeat the first pass or the generic white-mass/black-shadow slogan."
)
GROUPS={
 "identity_and_pose":{"face","eyes","nose","mouth","facial hair","hair","hat","pose","hands","clothing"},
 "objects_and_materials":{"object"},
}

def enabled(backstage):
    return not (Path(backstage)/"output/director-examiner/disabled").exists()

def check_cancel(cancel):
    if cancel and cancel():raise InterruptedError("Examiner cancelled.")

def queries(first):
    rows=first.get("items",[])
    for group,regions in GROUPS.items():
        facts=[str(i.get("region",""))+" "+str(i.get("fact","")) for i in rows if i.get("region") in regions and i.get("confidence") in ("high","medium")]
        # Generic coverage is a question, not an asserted feature of the photo.
        if group=="identity_and_pose":
            prefix="Icon visible facial landmarks expression hairstyle silhouette posture anatomy clothing observation uncertainty"
        else:
            prefix="Icon object geometry material boundaries reflection occlusion visible contents partial lettering recognition uncertainty"
        yield group,(prefix+" "+" ".join(facts))[:1400]

def targeted_notes(backstage,first,cancel):
    """Reuse Knowing and its existing cached CPU embeddings; no new model or network."""
    from .. import knowing as k
    if (k.home(backstage)/"disabled").exists():
        return [],[{"group":"all","mode":"disabled","selected":[]}]
    docs=[d for v in k.search_volumes(backstage) if v in ("seeing","doctrine") for d in k.corpus(v)]
    output=[];audit=[];seen=set()
    for group,q in queries(first):
        check_cancel(cancel)
        ranked,meta=k.rank(backstage,q,docs)
        selected=[];group_entries=[]
        for lesson,signals in ranked:
            if lesson.id in seen:continue
            entry={"group":group,"volume":lesson.volume,"id":lesson.id,"page":lesson.page,"advice":lesson.advice}
            if len(json.dumps(output+[entry],ensure_ascii=False))>1500 or len(json.dumps(group_entries+[entry],ensure_ascii=False))>750:continue
            # Each group competes separately, up to two bounded general principles.
            output.append(entry);group_entries.append(entry);selected.append({"id":lesson.id,"page":lesson.page,"volume":lesson.volume,**signals});seen.add(lesson.id)
            if len(selected)>=2:break
        audit.append({"group":group,"mode":meta.get("mode"),"selected":selected,"fallback":bool(meta.get("fallback_reason"))})
    check_cancel(cancel)
    return output,audit

def compare(first,second):
    def facts(result):
        return {re.sub(r"\W+"," ",i["fact"].casefold()).strip():i["fact"] for i in result.get("items",[]) if i.get("confidence")!="low"}
    a,b=facts(first),facts(second)
    return {"first_only":[a[x] for x in a if x not in b],"second_only":[b[x] for x in b if x not in a]}

def examine(backstage,first,context,second_call,emit,cancel,active=True):
    """Return final *proposed* inventory and audit; never approve or generate."""
    first=deepcopy(first)
    report={"version":VERSION,"mode":"single","first":first,"second":None,"retrieval":[],"warnings":[]}
    if not active or not enabled(backstage):
        return first,report
    check_cancel(cancel)
    emit("Alphonse · Examiner: retrieving targeted visual lessons (CPU)")
    try:
        notes,retrieval=targeted_notes(backstage,first,cancel)
        report["retrieval"]=retrieval
    except InterruptedError:raise
    except Exception as exc:
        notes=[];report["warnings"].append("Targeted retrieval unavailable: "+type(exc).__name__+". Second pass will still inspect the photo.")
    check_cancel(cancel)
    # Keep original existing first-pass context; add explicitly labeled hypotheses and guidance.
    # Exclude low-confidence proposals from the hypotheses to avoid priming guesses.
    tentative=[{"region":x["region"],"fact":x["fact"],"confidence":x["confidence"]} for x in first.get("items",[]) if x.get("confidence") in ("high","medium")]
    second_context=dict(context)
    second_context["examiner_tentative_observations_not_evidence"]=tentative
    second_context["examiner_targeted_education_not_evidence"]=notes
    emit("Alphonse · Examiner: re-reading original source, anatomy and objects (CPU)")
    try:
        result=second_call(second_context)
        check_cancel(cancel)
        if not isinstance(result,dict) or not isinstance(result.get("items"),list) or "uncertainty" not in result:
            raise ValueError("Invalid second-pass response")
        report["second"]=deepcopy(result)
        if not any(i.get("confidence") in ("high","medium") for i in result["items"]):
            report["mode"]="fallback"
            report["warnings"].append("Second pass found no high/medium-confidence items; showing the original proposals for manual review.")
            return first,report
        report["mode"]="two-pass"
        report["comparison"]=compare(first,result)
        if report["comparison"]["first_only"]:
            report["warnings"].append("First-pass facts not repeated verbatim in second pass may have been revised or omitted. Compare against the photograph before approving.")
        return result,report
    except InterruptedError:raise
    except Exception as exc:
        check_cancel(cancel)
        report["mode"]="fallback"
        report["warnings"].append("Second pass failed ("+type(exc).__name__+"); showing original unapproved proposals.")
        emit("Alphonse · Examiner unavailable; review first-pass inventory")
        return first,report

def summary(report):
    lines=["Examiner: "+report.get("mode","unknown")]
    for group in report.get("retrieval",[]):
        selected=", ".join(str(x.get("id","")) for x in group.get("selected",[])) or "none"
        lines.append(group["group"]+": "+selected)
    lines += report.get("warnings",[])
    for fact in report.get("comparison",{}).get("first_only",[]):
        lines.append("First pass only (verify): "+fact)
    return "\n".join(lines)
