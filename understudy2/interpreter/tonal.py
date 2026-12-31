"""Conservative descriptor classification from approved inventory, not pixels."""
import re
from dataclasses import replace
from . import school

DIRECTION=("Understudy Icon black and white portrait engraving of the supplied photograph. Draw deliberate solid black shapes and white openings, not a photograph. "
           "Faithful likeness, expression, proportions and pose. Keep light materials predominantly white with selective black contours and shadows; retain dark materials. "
           "Smooth tapered contours on white. Pure black and white; no photographic color, gray, gradients, hatching, stippling or invented details.")
# Recognize explicit descriptors, never infer color from object type or material.
MATERIALS={"straw":r"\bstraw\b","felt":r"\bfelt\b","denim":r"\bdenim\b","leather":r"\bleather\b",
           "fabric":r"\b(?:cotton|linen|wool|silk|fabric|cloth)\b","glass":r"\b(?:glass|glassware)\b",
           "metal":r"\b(?:metal|metallic|steel|chrome|brass|copper|alumini?um)\b","plastic":r"\bplastic\b","ceramic":r"\b(?:ceramic|porcelain)\b",
           "wood":r"\b(?:wood|wooden)\b","hair":r"\b(?:hair|mustache|moustache|beard|fur)\b"}
LIGHT=r"\b(?:white|light(?:[- ]colou?red)?|pale|cream[- ]colou?red|ivory[- ]colou?red|light tan|light beige)\b"
DARK=r"\b(?:black|dark(?:[- ]colou?red)?|deep navy|charcoal[- ]colou?red)\b"
# Exclude terms with local negation, quotes, or describing a different attribute.
def evidence_text(fact):
    # Apostrophes inside words are not opening quotation marks.
    t=re.sub(r"(?<!\w)(['\"])[^\n]*?\1","",fact.casefold())
    return t
def hits(pattern,t):
    out=[]
    for m in re.finditer(pattern,t,re.I):
        before=t[max(0,m.start()-45):m.start()]
        if re.search(r"\b(?:no|not|without|rather than|instead of)\s+(?:(?:a|an|the|any|very)\s+)?$",before):continue
        # Color of a reflection/shadow/trim is not the body material tone.
        after=t[m.end():m.end()+28]
        if re.match(r"[- ](?:like|looking|style|effect)\b",after):continue
        if re.match(r"\s+(?:shadow|shadows|highlight|highlights|reflection|reflections|trim|stripe|stripes|buttons|seam|seams|eyes|pupils|lettering|label)\b",after):continue
        out.append(m.group())
    return list(dict.fromkeys(out))

def classify(region,fact):
    t=evidence_text(fact)
    if region=="hat":
        design="cowboy hat" if hits(r"\bcowboy hat\b",t) else "hat/headwear"
    elif region=="object" and hits(r"\b(?:drinking glass|tumbler|goblet|glassware|vessel|glass)\b",t) and not hits(r"\b(?:eyeglasses|glasses|spectacles|lens|window)\b",t):
        design="vessel"
    elif region=="object" and hits(r"\b(?:dog|puppy|labrador|cat|kitten|horse)\b",t):design="animal"
    else:design=region
    materials=[k for k,v in MATERIALS.items() if hits(v,t)]
    if design=="vessel" and "glass" not in materials and not hits(r"\b(?:metal|plastic|ceramic|wood)\b",t):materials=[] # vessel shape alone is not material
    if region not in ("object","hat","clothing","hair","facial hair"):materials=[]
    # Multiple garments, colors, gradients or conflicting descriptors do not
    # justify a single polarity. Keep the original fact intact.
    light=hits(LIGHT,t);dark=hits(DARK,t)
    if region in ("face","eyes","nose","mouth","hands","pose","background"):
        tone="source_planes"
    elif design=="vessel" and hits(r"\b(?:opaque|frosted|dark tinted|black glass|colored glass|coloured glass)\b",t):
        tone="observed_vessel"
    elif design=="vessel" and ("glass" in materials or hits(r"\b(?:transparent|clear|translucent)\b",t)) and not dark:
        tone="transparent" if hits(r"\b(?:transparent|clear|translucent)\b",t) else "glass_geometry"
    elif light and (dark or hits(r"\bdarker\b",t)):tone="mixed"
    elif light:tone="light"
    elif dark:tone="dark"
    elif hits(r"\b(?:tan|beige|gray|grey|brown|red|blue|green)\b",t):tone="source_relative"
    else:tone="unknown"
    if design=="vessel" and tone not in ("transparent","glass_geometry","observed_vessel"):tone="observed_vessel"
    texture=hits(r"\b(?:woven|knitted|smooth|rough|woven texture|grain|ridged|glossy|matte)\b",t)
    return {"design":design,"material":materials[0] if len(materials)==1 else "mixed" if materials else "unknown",
            "materials":materials,"tone":tone,"light_cues":light,"dark_cues":dark,"texture":texture,
            "basis":"approved fact text only; no independent material or tone verification"}

def profile_for(region,fact,attrs):
    original=school.PROFILES[school.choose_profile(region,fact)]
    tone=attrs["tone"];design=attrs["design"];material=attrs["material"]
    # Every allowed textbook-selected option uses the same source-compatible
    # tonal rule. The book can select a technique, not supply material facts.
    def vetted(id,query,body,cue=r"tonal|light|shadow|highlight|negative space|plane|silhouette|contour"):
        return replace(original,query=query,fallback=body,options=(school.option(id,cue,body),))
    if region=="face":
        return vetted("face_tonal_planes","face likeness landmark spacing expression light dark planes restrained shadow",
            "preserve landmark spacing and expression; retain open lit planes and selective observed shadows")
    if design=="vessel" and tone=="observed_vessel":
        body="preserve visible vessel geometry and actual opacity and tonal relationships; retain only observed reflections"
        if hits(r"\bice\b",evidence_text(fact)):body+="; preserve visible angular ice edges"
        return vetted("vessel_observed_tone","vessel rim geometry material opacity observed tonal mass",
            body)
    if region=="hat":
        shape="preserve crown and brim silhouette" if design=="cowboy hat" else "preserve headwear silhouette"
        if material=="straw" or "woven" in attrs["texture"]:
            shape+="; simplify observed weave into broad shapes"
        if tone=="light":body=shape+"; keep illuminated surfaces predominantly white with selective structural shadows"
        elif tone=="dark":body=shape+"; retain the dark material mass with selective source-visible white openings"
        else:body=shape+"; preserve observed light and dark planes"
        return vetted("hat_"+tone,"hat headwear brim crown material woven straw tonal hierarchy "+tone,body)
    if region in ("hair","facial hair","clothing") or design=="animal" or (region=="object" and tone in ("light","dark","mixed") and design!="vessel"):
        if region=="facial hair" and tone=="light":
            body="retain the white hair silhouette" if "white" in attrs["light_cues"] else "retain the light facial hair silhouette"
            body+=" with selective dark separations from lip and cheek"
        elif region in ("hair","facial hair") and tone=="dark":
            body="retain coherent dark hair masses with selective source-visible highlights and observed separations"
        elif region=="clothing" and tone=="light":
            body="use broad white masses with selective observed fold shadows and drape"
        elif region=="clothing" and tone=="dark":
            body="retain broad dark garment masses and selective observed white highlights; preserve fold direction and overlap"
        elif design=="animal" and tone=="dark":
            body="retain the dark animal coat with selective source-visible white highlights and silhouette separations"
        elif design=="animal" and tone=="light":
            body="retain light coat masses with selective observed dark contours and shadows"
        elif tone=="mixed":
            body="keep distinct source-supported light and dark regions separate; open the light regions and retain darker regions without reversing their relative values"
        elif tone=="light":
            body="retain source-supported light masses with selective dark structural contours"
        elif tone=="dark":
            body="retain source-supported dark masses with selective observed white openings"
        else:
            if region=="clothing":return school.PROFILES["clothing"]
            if region=="facial hair":return school.PROFILES["facial_hair"]
            return original
        return vetted("tonal_"+tone+"_"+region.replace(" ","_"),region+" "+tone+" material tonal hierarchy silhouette form",body)
    return original
