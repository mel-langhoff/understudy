"""Explicit FLUX direction profiles, without retraining or changing model files."""
from dataclasses import dataclass,asdict,replace
import hashlib,json,re

VERSION="1.0"
PROFILES={
    "original":"Original — current sampler and Interpreter prompt",
    "focus":"Obedience — priority prompt only",
    "fidelity":"Likeness — denoise capped at 0.78 only",
    "combined":"Combined — priority prompt + denoise cap",
}
DEFAULT="focus"
def digest(text):return hashlib.sha256(text.encode("utf8")).hexdigest()
def match(pattern,text):return bool(re.search(pattern,text,re.I))
def priorities(rows):
    """The original approved prompt remains intact. Only strengthen controlled
    constraints for facts that survived the Interpreter, not facts omitted for
    uncertainty. Never override artist-authored treatments."""
    out=[]
    for row in rows:
        # Interpreter 3 owns tonal classification and wording; do not reapply legacy color heuristics.
        if row.get("tonal") is not None:continue
        if not row.get("compiled") or row.get("status") in ("artist_instruction","distinct_artist_instruction","uncertain","white_background"):continue
        region=row.get("region");fact=row.get("fact","")
        if region=="facial hair" and match(r"\bwhite\b",fact) and not match(r"\b(?:not|no|without)\s+white\b",fact):
            out.append(("white_hair","Keep the observed white facial hair predominantly white; use only selective source-supported dark separations.",row["row"]))
        if region=="clothing" and match(r"\b(?:light|white|pale|light-colored)\b",fact) and not match(r"\b(?:dark|black|not|no|without)\b",fact):
            out.append(("light_fabric","Keep the observed light clothing predominantly white, with a few deliberate dark fold masses; do not turn it into a dark garment.",row["row"]))
        if region=="object" and match(r"\b(?:drinking glass|glass|tumbler|goblet|glassware|transparent vessel)\b",fact) and not match(r"\b(?:eyeglasses|glasses|spectacles|opaque|no glass|without glass)\b",fact):
            out.append(("glass","Keep the vessel visually transparent through visible rim geometry, white openings and selective reflections; avoid an opaque black fill.",row["row"]))
    # Do not add a priority if the artist supplied a distinct instruction for its
    # region elsewhere, since that could intentionally direct a different balance.
    manual_regions={r.get("region") for r in rows if r.get("status") in ("artist_instruction","distinct_artist_instruction")}
    mapping={"white_hair":"facial hair","light_fabric":"clothing","glass":"object"}
    seen=set();result=[]
    for code,clause,row in out:
        if code not in seen and mapping[code] not in manual_regions:
            seen.add(code);result.append({"rule":code,"row":row,"text":clause})
    return result

@dataclass(frozen=True)
class Plan:
    profile:str
    prompt:str
    settings:dict
    priorities:list
    original_prompt_sha256:str
    original_settings:dict
    notes:list
    version:str=VERSION
    def to_dict(self):return asdict(self)

def plan(compiled,settings,profile=DEFAULT,directed=True):
    if profile not in PROFILES:raise ValueError("Unknown FLUX profile")
    original=asdict(settings);original.pop("prompt_text",None)
    if not directed:profile="original"
    prompt=compiled.prompt;notes=[];focus=[];denoise=settings.denoise
    if profile in ("focus","combined"):
        focus=priorities(compiled.rows)
        # Preserve the learned Icon style trigger at the front, put brief
        # priority requirements before the inventory, retain every approved
        # clause verbatim. This is an experiment, not attention weighting.
        if focus:
            addition=" Priority rendering requirements: "+" ".join(x["text"] for x in focus)
            marker=" Source fidelity: "
            if marker in prompt:prompt=prompt.replace(marker,addition+marker,1)
            else:prompt+=addition
            if len(prompt)>12000:
                prompt=compiled.prompt;focus=[];notes.append("Priority text omitted: existing engine prompt limit.")
        else:notes.append("No compatible priority clauses for this inventory; original prompt retained.")
    if profile in ("fidelity","combined"):
        denoise=min(denoise,.78)
        if denoise==settings.denoise:notes.append("Denoise already at or below 0.78.")
        else:notes.append("Lower denoise is an experimental source-fidelity control and may reduce stylization.")
    planned=replace(settings,prompt_text=prompt,denoise=denoise)
    if hasattr(planned,"validate"):planned.validate()
    return Plan(profile,prompt,asdict(planned),focus,digest(compiled.prompt),original,notes)

def apply(settings,planned):
    """Only sanctioned prompt and denoise fields may change."""
    original=asdict(settings);original.pop("prompt_text",None)
    if original!=planned.original_settings:raise ValueError("Sampler changed since preview; refresh FLUX plan.")
    result=replace(settings,prompt_text=planned.prompt,denoise=planned.settings["denoise"])
    if asdict(result)!=planned.settings:raise ValueError("FLUX plan mismatch.")
    if hasattr(result,"validate"):result.validate()
    return result

def summary(planned):
    if isinstance(planned,Plan):planned=planned.to_dict()
    st=planned["settings"]
    return (PROFILES[planned["profile"]]+f"\nSeed {st['seed']} · denoise {st['denoise']:g} · CFG {st['cfg']:g} · LoRA {st['strength']:g} · {st['steps']} steps · {st['edge']}px"
            +"\n"+"\n".join(planned["notes"]))

def correction_advice(review,current_profile="original"):
    """Use existing source-bound critique to suggest the next *manual* action.
    Raw/proof distinction keeps needless GPU reruns out of the proof-only case."""
    issues=review.get("issues",[])
    if not issues or review.get("uncertainty_level","low")!="low":
        return ["Inspect source, raw and proof manually; no automatic retry."]
    confident=[i for i in issues if i.get("confidence")=="high"]
    if not confident:return ["No high-confidence discrepancy; compare manually."]
    stages={i.get("stage") for i in confident}
    result=[]
    if "binary_loss" in stages:
        result.append("Proof-only loss: compare Detailed proof at nearby thresholds before running FLUX again.")
    if "raw_geometry" in stages:
        result.append("Raw geometry mismatch: test Likeness (denoise capped at 0.78) with the same seed and original prompt; lower denoise may retain more source texture.")
    if stages & {"raw_shading","raw_missing"}:
        if current_profile in ("focus","combined"):
            result.append("Raw direction mismatch despite priority prompt: inspect the source facts and compare the single-control Likeness profile. Do not automatically regenerate.")
        else:result.append("Raw direction mismatch: test Obedience with the same sampler; inspect the generated tonal relationships and missing details manually.")
    return result or ["Inspect source, raw and proof manually; no automatic retry."]
