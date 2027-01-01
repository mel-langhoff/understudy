"""Evidence-aware feature audit. A model verdict is provisional, never artist approval."""
from collections import Counter

VERSION="2.0"
VERDICTS=("pass","partial","fail","uncertain")
STAGES=("none","raw_geometry","raw_missing","raw_shading","binary_loss","uncertain")
REGIONS=("face","eyes","nose","mouth","facial hair","hair","hat","clothing","hands","object","background","pose")
GUIDANCE=(
 "Audit EVERY numbered item, including successful ones. Examine source, raw and proof in that order. "
 "Respect each item's scope and actual compiled rendering direction: baseline background means assess white ground, not original scenery. "
 "An omitted uncertain item is not a requirement; return uncertain for it. Undirected items are source-fidelity observations, not proof of prompt obedience. "
 "Return one assessment per item, with raw and proof independently rated pass, partial, fail or uncertain. "
 "Pass requires visible positive evidence, partial means recognizable but compromised, fail means visible mismatch or absence. "
 "State concise image-specific evidence for both ratings, not a repeated fact or a textbook quotation. "
 "If any feature cannot be seen clearly, mark it uncertain; use low confidence when ambiguous. "
 "Cause raw_geometry, raw_missing or raw_shading only when the raw already shows the defect. "
 "Use binary_loss only when raw passes but proof loses that feature. Use none if both pass. "
 "Never claim verified likeness, overall image success or permission to regenerate. Do not invent source details. "
 "For a critical_audit context, follow the skeptical second-pass inspection instructions, including separate Raw: and Proof: evidence. Do not infer an image feature from the prompt. " 
 "Do not copy textbook scenarios into observations. Do not confuse a correct rendering with an exact photographic texture."
)
def schema(d):
    return d.obj({"assessments":d.arr(d.obj({
        "item":{"type":"integer","minimum":1,"maximum":8},
        "raw":{"type":"string","enum":list(VERDICTS)},
        "proof":{"type":"string","enum":list(VERDICTS)},
        "cause":{"type":"string","enum":list(STAGES)},
        "evidence":d.txt(220),
        "confidence":{"type":"string","enum":["high","medium","low"]}
    }),8),"uncertainty":d.txt(400),"uncertainty_level":{"type":"string","enum":["high","medium","low"]}})

def audit_context(items,compiled_rows=None,directed=False,priorities=None):
    compiled={r["row"]:r for r in (compiled_rows or []) if "row" in r}
    priorities=priorities or []
    result=[]
    for n,item in enumerate(items,1):
        c=compiled.get(n,{})
        if item["region"]=="background":scope="baseline_background";direction="White negative-space ground; do not preserve original scenery."
        elif directed and c.get("status")=="uncertain":scope="omitted_uncertain";direction=""
        elif directed and c.get("compiled"):scope="directed";direction=c["compiled"]
        else:scope="not_in_directed_prompt";direction="Compare source fidelity only, not an asserted FLUX instruction."
        result.append({"id":n,"region":item["region"],"fact":item["fact"],"scope":scope,
            "actual_direction":direction,"priorities":[p["text"] for p in priorities if p.get("row")==n and scope=="directed"]})
    return result

def evaluate(items,response,compiled_rows=None,directed=False):
    """Never infer a pass from absence of a reported discrepancy.
    Missing, duplicate, low-confidence or inconsistent assessments stay unresolved.
    """
    rows=response.get("assessments",[])
    by_id={}
    for r in rows:
        if isinstance(r,dict) and type(r.get("item")) is int and 1<=r["item"]<=len(items):
            by_id.setdefault(r["item"],[]).append(r)
    # Older or failed structured passes can still carry issues, but never imply passes.
    legacy=response.get("issues",[])
    contexts=audit_context(items,compiled_rows,directed)
    results=[];issues=[]
    for n,item in enumerate(items,1):
        scope=contexts[n-1]["scope"]
        out={"item":n,"region":item["region"],"fact":item["fact"],"scope":scope,
            "raw":"not_assessed","proof":"not_assessed","confidence":"none","cause":"uncertain",
            "evidence":"","status":"not_assessed"}
        if scope=="omitted_uncertain":
            out["evidence"]="Interpreter withheld an uncertain claim; not a directed requirement."
            results.append(out);continue
        matches=by_id.get(n,[])
        if len(matches)==1:
            r=matches[0];raw=r.get("raw");proof=r.get("proof");cause=r.get("cause")
            confidence=r.get("confidence");evidence=r.get("evidence","")
            valid=raw in VERDICTS and proof in VERDICTS and cause in STAGES and isinstance(evidence,str) and bool(evidence.strip())
            # A cause must agree with the stated raw/proof ratings.
            if cause=="none" and (raw!="pass" or proof!="pass"):valid=False
            if isinstance(cause,str) and cause.startswith("raw_") and raw not in ("partial","fail"):valid=False
            if cause=="binary_loss" and (raw!="pass" or proof not in ("partial","fail")):valid=False
            if not valid or confidence!="high" or response.get("uncertainty_level")!="low" or "uncertain" in (raw,proof,cause):
                out.update(raw="uncertain",proof="uncertain",confidence=confidence or "none",
                           cause="uncertain",evidence=evidence if isinstance(evidence,str) else "",status="uncertain")
            else:
                status="fail" if "fail" in (raw,proof) else "partial" if "partial" in (raw,proof) else "pass"
                out.update(raw=raw,proof=proof,cause=cause,confidence=confidence,evidence=evidence,status=status)
            if out["status"]!="pass":
                issues.append({"item":n,"stage":out["cause"],"evidence":out["evidence"] or "Inconsistent assessment; inspect manually.","confidence":out["confidence"] if out["status"]!="uncertain" else "low"})
        elif len(matches)>1:
            out.update(status="uncertain",raw="uncertain",proof="uncertain",evidence="Duplicate assessments; inspect manually.")
        elif not rows:
            for old in legacy:
                if old.get("item")==n:
                    out.update(status="uncertain",raw="uncertain",proof="uncertain",evidence=old.get("evidence",""),confidence=old.get("confidence","none"))
                    issues.append(old)
                    break
        results.append(out)
    return {"version":VERSION,"kind":"provisional_ai_assessment","rows":results,"counts":dict(Counter(r["status"] for r in results)),"issues":issues,
            "coverage":sum(r["status"] in ("pass","partial","fail") for r in results),"total":len(results)}

def summary(report):
    if not report:return "No feature audit yet."
    lines=["Auditor · provisional visual assessments (not artist approval)"]
    for r in report.get("rows",[]):
        lines.append(f'{r["item"]}. {r["region"]}: raw {r["raw"]} / proof {r["proof"]} · {r["scope"]}'+(" — "+r["evidence"] if r.get("evidence") else ""))
    c=report.get("counts",{})
    lines.append(f'Assessed with high confidence: {report["coverage"]}/{report["total"]}; pass {c.get("pass",0)}, partial {c.get("partial",0)}, fail {c.get("fail",0)}. Unresolved rows are not passes.')
    if report.get("critical_pass"):
        lines.append("Independent critical pass: "+report["critical_pass"])
        m=report.get("pixel_checks",{})
        if m.get("status")=="measured":
            support=m.get("raw_edge_supported_by_proof")
            lines.append(f"Pixel clues: {m['tonal_window_count']} possible light-to-dark windows; raw-edge support "+(f"{support:.1%}" if support is not None else "unavailable")+". Not semantic verification.")
        else:lines.append("Pixel clues unavailable: "+m.get("reason","unknown"))
    if any(r.get("assessment_origin")=="artist" for r in report.get("rows",[])):
        lines.append("Artist-confirmed discrepancies override AI verdicts; unreviewed rows remain provisional.")
    return "\n".join(lines)
