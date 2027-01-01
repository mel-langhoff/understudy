"""Text-only inventory preflight. Does not add or verify image facts."""
import re
from dataclasses import dataclass
from . import tonal
HEAD=re.compile(r"\b(?:cowboy hat|straw hat|felt hat|fedora|sombrero|beret|baseball cap|bowler hat|sun hat|beanie)\b",re.I)
OTHER=re.compile(r"\b(?:man|woman|person|child|dog|cat|figure|wearing|label|printed|drawing|image|picture|logo|sign)\b",re.I)
PIXELS=re.compile(r'\b\d+(?:\.\d+)?\s*(?:px|pixels?)\b',re.I)
UNKNOWN=re.compile(r"\b(?:unknown|uncertain|unclear|possibly|maybe|likely|ambiguous|unreadable|low[- ]confidence)\b",re.I)
OPEN=re.compile(r"\b(?:open|unbuttoned|unzipped)\b",re.I)
INNER=re.compile(r"\b(?:inner|underneath|undershirt|underlayer|beneath|over (?:a |an |the )?(?:shirt|top|sweater)|t-shirt)\b",re.I)
GARMENT=re.compile(r"\b(?:jacket|outer shirt|coat|cardigan|vest|blazer)\b",re.I)
DARK_FILL=re.compile(r"\b(?:fill|render|draw|make|paint|turn|keep)\b[^.;,]{0,60}\b(?:entire|whole|all|uniformly|predominantly|solid)\b[^.;,]{0,35}\b(?:black|dark)\b",re.I)
LIGHT_FILL=re.compile(r"\b(?:fill|render|draw|make|paint|turn|keep)\b[^.;,]{0,60}\b(?:entire|whole|all|uniformly|predominantly|solid)\b[^.;,]{0,35}\b(?:white|light)\b",re.I)
NEG=re.compile(r"\b(?:do not|don't|never|avoid|not|without|no)\b",re.I)
SHADOW=re.compile(r"\b(?:shadow|shadows|contour|contours|fold|folds|seam|seams|trim|highlight|highlights|opening|openings|rim)\b",re.I)
@dataclass(frozen=True)
class Finding:
    row:int
    code:str
    severity:str
    message:str
    def line(self):return f"Inspector row {self.row} [{self.severity}] {self.message}"
def inspect(items):
    findings=[]
    def add(i,code,severity,msg):findings.append(Finding(i,code,severity,msg))
    for i,item in enumerate(items,1):
        region=item.get("region");fact=item.get("fact");raw=item.get("instruction")
        if not isinstance(fact,str) or not isinstance(raw,str) or not isinstance(region,str):continue
        # Low-confidence rows are already omitted by Interpreter. Do not convert them into verified facts.
        if item.get("confidence")=="low" or UNKNOWN.search(fact):continue
        f=tonal.evidence_text(fact)
        attrs=tonal.classify(region,fact)
        if region=="object" and HEAD.search(f) and not OTHER.search(f):
            add(i,"headwear_category","block","Standalone headwear belongs in region 'hat', not 'object'. Change the category; do not add unseen facts.")
        if (region=="hat" or (region=="object" and HEAD.search(f) and not OTHER.search(f))) and attrs["material"] in ("straw","felt") and attrs["tone"]=="unknown":
            severity="warning" if re.search(r"\b(?:not|no|without)\s+(?:white|black|light|dark|pale)\b",f,re.I) else "block"
            add(i,"hat_tone",severity,"Headwear material is named but its positive tone is missing. Describe the observed color/value (light tan, dark brown, etc.) only if visible; otherwise mark uncertainty so the Interpreter can omit the uncertain feature. A negated color does not establish its opposite.")
        if PIXELS.search(fact):
            add(i,"unsupported_fact_measurement","block","Numeric pixel dimension in source fact has no verified measurement channel. Remove it; describe relative proportions instead.")
        if PIXELS.search(raw):
            if item.get("artist_instruction") is True or (item.get("artist_instruction") is None and not re.match(r"(?i)^\s*Icon(?: style)?\s*:",raw) and re.search(r"\b(?:preserve|retain|render|keep|simplify|use|maintain|leave|define|separate|emphasize|exclude|omit|avoid|do not|represent|respect|show|draw|protect|cut|construct|build|taper|merge|reduce|make|set|resize)\b",raw,re.I)):
                add(i,"unsupported_directive_measurement","block","Pixel dimension in drawing instruction is unsupported in this inventory. Remove it and describe relative geometry.")
            else:
                add(i,"ai_measurement","warning","Unverified pixel estimate in machine paraphrase. It is not an approved measurement; Interpreter replaces paraphrases with feature-specific technique.")
        if region=="clothing" and GARMENT.search(f) and OPEN.search(f) and not INNER.search(f):
            add(i,"check_visible_underlayer","warning","Outer garment is open. If a different inner garment is visible, describe its relative tone separately. Do not invent an unseen layer.")
        if region=="clothing" and INNER.search(f) and attrs["tone"] in ("light","dark","unknown"):
            add(i,"layer_tone","warning","Check that visible outer and inner garments each have a supported relative value; do not infer a single tone for both.")
        for clause in re.split(r"[.;,]",raw):
            if NEG.search(clause) or SHADOW.search(clause):continue
            if attrs["tone"]=="light" and DARK_FILL.search(clause):
                add(i,"light_dark_conflict","block","Instruction reverses a confirmed light material into a broad dark fill. Preserve its light mass and selective observed shadows.")
            if attrs["tone"]=="dark" and LIGHT_FILL.search(clause):
                add(i,"dark_light_conflict","block","Instruction reverses a confirmed dark material into a broad white fill. Preserve its dark mass and selective highlights.")
    return findings
def preflight(items):
    findings=inspect(items)
    blockers=[f for f in findings if f.severity=="block"]
    if blockers:
        raise ValueError("Inspector: correct the inventory before approving/drawing.\n"+"\n".join(f.line() for f in blockers))
    return [f.line() for f in findings]
