"""Deterministic technical responses for the known Icon workflow. Read-only."""
from pathlib import Path
import json,re,math

RUN_ID=re.compile(r"\d{8}-\d{6}-[a-f0-9]{8}\Z")
BASE="20261230-133027-c5332a5d"
# Values previously supplied by Mel in terminal output and the strength receipt.
# Not claimed to be a live filesystem inspection or artist approval.
CASE=(
    ("LoRA strength","20261230-151421-15742c7c","1.00 → 0.50",.1854,.2125,.6980),
    ("denoise","20261230-153543-b9b1ee2b","0.90 → 0.78",.1372,.2022,.6107),
    ("prompt text","20261230-162259-6cb622d3","Interpreter 3 prompt",.0288,.0935,.4775),
)
RULES=(
    "Understudy Icon global proof: pixels with grayscale value below the threshold become black. "
    "A higher threshold adds (or retains) black pixels; a lower threshold removes (or retains) black pixels. "
    "This is a proof-only control; it does not modify FLUX raw art. Other proof algorithms can behave differently. "
    "Do not use a higher global threshold to fix excessive black coverage. "
    "LoRA strength is not 'density'; denoise is not brightness; CFG is guidance, not a regional brightness control. "
    "Do not invent local FLUX settings. Preserve source-relative tones, likeness, and source-supported shadows."
)
INTENT=re.compile(r"\b(?:threshold(?:ing)?|denoise|cfg|lora|flux|raw generation|binary (?:proof|conversion|engraving)|proofs?|intelligent ink|tonal (?:hierarchy|relationships|values)|straw hat|density setting|focused conditioning)\b",re.I)
ACTIONS=re.compile(r"\b(?:why|how|what|which|should|recommend|settings?|fix|correct|dark|light|black|white|preserve|increase|decrease|highest|lowest|diagnose|compare|techniques?)\b",re.I)
def handles(text):
    t=text.strip()
    if re.match(r"(?i)^/review(?:\s|$)",t):return True
    if re.match(r"(?i)^(?:/remember|/forget|/theme|/personality|remember that|forget that)\b",t):return False
    if not INTENT.search(t) or not ACTIONS.search(t):return False
    return True
def number(v,lo=0,hi=1):
    return type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi
def get_json(path,root):
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):return None
    if path.stat().st_size>2_000_000:return None
    try:
        obj=json.loads(path.read_text(encoding="utf-8-sig"))
        return obj if isinstance(obj,dict) else None
    except (OSError,ValueError,UnicodeError):return None
def root_runs(backstage):
    return (Path(backstage)/"output/icon-gold-studio").resolve()
def receipt(backstage,id):
    if not RUN_ID.fullmatch(id):return None
    root=root_runs(backstage);folder=root/id
    if folder.is_symlink() or not folder.resolve().is_relative_to(root):return None
    record=get_json(folder/"laboratory.json",root)
    if not record:return None
    c=record.get("comparison")
    if not isinstance(c,dict) or c.get("changed_other_controls")!=[]:return None
    if c.get("status") not in ("controlled_strength_comparison","controlled_denoise_comparison","controlled_prompt_text_comparison"):return None
    # The receipt must actually identify the requested candidate and a valid baseline.
    def leaf(x):return re.split(r"[/\\]",x)[-1] if isinstance(x,str) else ""
    if leaf(c.get("candidate"))!=id or not RUN_ID.fullmatch(leaf(c.get("baseline"))):return None
    for k in ("baseline_metrics","candidate_metrics"):
        m=c.get(k)
        if not isinstance(m,dict) or not all(number(m.get(v)) for v in ("raw_dark_fraction","proof_dark_fraction","raw_edge_supported_by_proof")):return None
    return c
def percent(x):return f"{100*x:.2f}%"
def metric(m):return "raw "+percent(m["raw_dark_fraction"])+", proof "+percent(m["proof_dark_fraction"])+", edge support "+percent(m["raw_edge_supported_by_proof"])
def saved_run(backstage,id):
    if not RUN_ID.fullmatch(id):return "Use a valid run ID: YYYYMMDD-HHMMSS-8hex."
    root=root_runs(backstage);folder=root/id
    if folder.is_symlink() or not folder.resolve().is_relative_to(root):return "Run folder not available."
    r=get_json(folder/"report.json",root);c=receipt(backstage,id)
    if not r and not c:return f"No readable report or compatible laboratory receipt for {id}. Nothing was generated."
    out=[f"Technical supervisor · saved run {id}"]
    if r:
        st=r.get("settings",{})
        if isinstance(st,dict):
            info=[f"{k}={st[k]}" for k in ("seed","denoise","cfg","strength","steps","edge") if number(st.get(k),0,1e20)]
            if info:out.append("Saved report settings: "+", ".join(info))
    if c:
        out.append("Controlled comparison recorded in local laboratory.json: "+c["status"]+".")
        out.append("Baseline: "+metric(c["baseline_metrics"])+". Candidate: "+metric(c["candidate_metrics"])+".")
    else:out.append("No compatible controlled comparison receipt; cannot attribute a cause from this report alone.")
    out.append("These are whole-frame metrics, not material-region measurements, likeness or approval. Raw and proof need visual comparison.")
    return "\n\n".join(out)
def cowboy(backstage):
    out=["Technical supervisor · Cowboy case (read-only; no model call).",
         "Prior baseline "+BASE+": raw dark fraction 17.40%, binary proof 18.80%, raw-edge support 86.04% (Mel's previously supplied terminal comparison)."]
    for label,id,value,raw,proof,edge in CASE:
        c=receipt(backstage,id)
        if c and re.split(r"[/\\]",c["baseline"])[-1]==BASE:
            out.append(f"{label} · {id} ({value}): local saved controlled receipt, baseline {metric(c['baseline_metrics'])}; candidate {metric(c['candidate_metrics'])}.")
        else:
            out.append(f"{label} · {id} ({value}): previous supplied comparison, not re-read from disk; raw {percent(raw)}, proof {percent(proof)}, edge support {percent(edge)}.")
    out.extend([
        "Observations: reduced LoRA strength did not reduce whole-frame darkness in that run. Lower denoise reduced raw darkness but increased proof darkness. The Interpreter prompt reduced both fractions but the artist's comparison showed a photograph-like raw result, not an acceptable engraving. Earlier generated raw artwork already depicted light straw and denim too dark; conversion also lost facial detail. These trials do not establish the sole cause, regional tonal accuracy, or a better likeness.",
        "Next controlled test: correct the approved inventory to hat / light tan woven straw; clothing / light denim with darker inner shirt; facial hair / light gray. Keep the Icon engraving style cue, seed, LoRA, CFG, denoise and steps fixed. Compare raw first. If the raw is already wrong, revise only the generation prompt or a single generation control. If the raw is acceptable but proof loses detail, compare modestly lower global proof thresholds on the SAME raw artwork. Never crank up darkness to correct darkness.",
        "No automatic run, settings change or journal write. Whole-frame dark fractions include the white background. Visual artist review is required."
    ])
    return "\n\n".join(out)
def respond(backstage,text):
    if not handles(text):return None
    t=text.casefold()
    if re.match(r"(?i)^/review(?:\s|$)",text.strip()):
        arg=text.strip()[7:].strip()
        if arg.casefold()=="cowboy":return cowboy(backstage)
        if not arg:return "Use /review cowboy or /review RUN-ID. Technical reviews are read-only."
        return saved_run(backstage,arg)
    if ("inventory" in t or "source fact" in t) and any(x in t for x in ("cowboy","straw hat","denim")):
        return ("For the previously reviewed cowboy photograph, replace these rows (verify against the actual source first):\n\n"
                "hat | Light tan woven straw cowboy hat with curved brim and creased crown | Icon: preserve hat silhouette and light material.\n"
                "clothing | Light-colored denim outer shirt and darker burgundy inner shirt | Icon: preserve relative tonal values and folds.\n"
                "facial hair | Light gray mustache with curved ends | Icon: preserve light hair silhouette.\n"
                "object | Transparent drinking glass containing ice and liquid | Icon: preserve vessel geometry.\n\n"
                "Keep the other verified source facts. Remove guessed pixel dimensions and unconfirmed lettering. "
                "The hat must be in region hat, not object. Do not hard-code brightness globally or change LoRA, CFG, seed or denoise for this prompt-only comparison. "
                "Use /review cowboy only if you want the full experiment history. No settings changed.")
    if "cowboy" in t or any(x in t for x in ("straw hat","denim","intrinsic tonal")):
        return cowboy(backstage)+"\n\n"+RULES
    return ("Technical supervisor · verified control semantics, not a model-generated diagnosis.\n\n"+RULES+
            "\n\nFirst compare the same raw illustration and saved proof. If raw shading or geometry is wrong, fix the generation stage; if raw is acceptable and conversion loses detail, test modestly lower global thresholds without generating again. No numerical setting guarantees likeness. Use /review cowboy for the existing case or /review RUN-ID for a saved local report and any matching controlled receipt. No settings changed.")
