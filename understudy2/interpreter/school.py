"""A bounded, local concept selector. Textbooks select vetted techniques; they never
supply image facts, executable instructions or arbitrary text to the image prompt."""
from dataclasses import dataclass, replace
import re
from pathlib import Path

@dataclass(frozen=True)
class Option:
    id: str
    cue: str
    instruction: str

@dataclass(frozen=True)
class Profile:
    topic: str
    query: str
    fallback: str
    options: tuple

def option(id,cue,instruction):return Option(id,cue,instruction)
PROFILES={
 "white_hair":Profile(r"mustache|moustache|beard|facial hair|hair envelope|hair silhouette",
  "white mustache beard hair envelope negative space silhouette lip boundary coherent tonal mass",
  "retain the white hair silhouette and observed separations",
  (option("white_hair_mass",r"mass|envelope|silhouette","preserve the white hair silhouette as a coherent tonal mass with selective observed dark separations"),
   option("white_hair_edges",r"boundary|outline|edge|asymmetr","retain the white hair silhouette and source-specific edge asymmetry"))),
 "facial_hair":Profile(r"mustache|moustache|beard|facial hair|hair envelope","facial hair beard mustache envelope lip separation boundary",
  "preserve the hair envelope and separation from the lips",
  (option("hair_envelope",r"envelope|mass|silhouette","organize facial hair into coherent masses; preserve observed lip and cheek separations"),
   option("hair_boundary",r"boundary|outline|asymmetr","retain the source-specific facial hair outline and asymmetry"))),
 "face":Profile(r"\b(?:face|facial|portrait|likeness|anatomy)\b","facial likeness landmark spacing expression facial planes selective contour",
  "preserve landmark spacing and expression",
  (option("face_planes",r"plane|shadow mass|tonal mass","preserve landmark spacing and expression; model observed facial planes with connected shadow masses"),
   option("face_landmarks",r"landmark|proportion|spacing|expression","protect landmark spacing, expression and selective identity-defining contours"))),
 "eyes":Profile(r"eye|eyelid|gaze|pupil","eyelid gaze eye shape visible opening","retain eyelid contours, gaze and selective white openings",
  (option("eye_openings",r"opening|eyelid|gaze","retain source-specific eyelid contours and gaze; keep visible openings distinct"),)),
 "nose":Profile(r"nose|nasal|nostril","nose planes contour nostril shadow boundary","use selective contours and connected shadow shapes",
  (option("nose_planes",r"plane|shadow|contour","define observed nose planes with selective contours and connected shadow shapes"),)),
 "mouth":Profile(r"mouth|lip|expression","mouth lip contour expression separation","preserve lip contours and expression",
  (option("lip_separation",r"lip|opening|separat","preserve lip contours, expression and visible separations without a uniform outline"),)),
 "hair":Profile(r"hair|curls|locks","hair silhouette envelope locks coherent masses","organize the hair silhouette into coherent masses",
  (option("hair_groups",r"mass|envelope|group|silhouette","organize observed hair into coherent silhouette masses and selective negative-space separations"),)),
 "hat":Profile(r"hat|headwear|brim|crown","headwear hat brim crown silhouette overlap","preserve silhouette and observed planes",
  (option("hat_planes",r"brim|crown|plane|silhouette","preserve headwear silhouette and observed plane changes; use restrained black shadow shapes"),)),
 "cowboy_hat":Profile(r"hat|headwear|brim|crown","cowboy hat crown brim silhouette projection","preserve crown and brim silhouette",
  (option("crown_brim",r"brim|crown|silhouette","preserve crown and brim silhouette, negative-space separation and observed shadow planes"),)),
 "light_fabric":Profile(r"fabric|cloth|garment|fold|drape|denim","light clothing white mass fold drape fabric shadow","use broad white masses with selective observed fold shadows",
  (option("light_fold_masses",r"fold|drape|ridge|valley","use broad white masses with selective observed fold shadows; retain major drape and overlap"),
   option("fabric_edges",r"silhouette|seam|collar","preserve white tonal masses and source-supported garment boundaries"))),
 "clothing":Profile(r"fabric|cloth|garment|fold|drape|denim","fabric garment drape fold silhouette tonal shapes","simplify visible folds into coherent tonal masses",
  (option("fabric_drape",r"fold|drape|ridge|valley","simplify observed fold direction and drape into coherent tonal masses"),)),
 "pose":Profile(r"pose|posture|gesture|body|proportion","pose gesture anatomy relative body proportions visible overlap","retain gesture and relative body proportions",
  (option("pose_overlap",r"overlap|occlusion|proportion|gesture","retain gesture and relative body proportions; preserve observed overlaps"),)),
 "hands":Profile(r"hand|finger|grip|joint","visible hands finger silhouette overlap joint relationships","retain visible finger silhouette and joint relationships",
  (option("hand_overlap",r"overlap|occlusion|grip|joint","retain visible finger silhouette, joint relationships and observed overlaps"),)),
 "eyewear":Profile(r"eyewear|eyeglass|spectacle|glasses|sunglasses","eyeglasses eyewear frame geometry lens visible eye occlusion","retain visible frame geometry and lens openings",
  (option("eyewear_occlusion",r"occlu|frame|lens","retain visible frame geometry, lens openings and observed facial occlusion"),)),
 "glass":Profile(r"glass|vessel|tumbler|goblet|rim|refraction|transparen","transparent vessel glass rim elliptical geometry reflection bands silhouette","preserve vessel silhouette and visible reflection bands",
  (option("glass_rim",r"rim|ellip|wall thickness|base","preserve vessel silhouette, visible rim geometry and selective reflection bands"),
   option("glass_reflection",r"reflection|refraction|highlight","preserve vessel silhouette and selective reflection bands; avoid solid black fill"))),
 "liquid":Profile(r"glass|vessel|liquid|contents|tumbler|goblet","transparent glass vessel liquid content boundaries reflection fill level","preserve visible vessel and contents boundaries using selective white openings",
  (option("liquid_separation",r"liquid|contents|fill level|boundary|boundaries","preserve visible vessel and contents boundaries using selective white openings; do not invent a fill line"),)),
 "ice":Profile(r"\bice\b|glass|vessel|tumbler","glass vessel ice angular edges overlap reflection contents","preserve visible angular ice edges and vessel boundaries",
  (option("ice_geometry",r"angular|\bice\b|overlap","preserve visible angular ice edges, overlaps and vessel boundaries with selective highlights"),)),
 "metal":Profile(r"metal|metallic|steel|chrome|silver|brass|copper","reflective metal silhouette specular directional highlights geometry","retain observed component geometry and selective highlights",
  (option("metal_highlights",r"highlight|reflect|specular","define observed metal geometry with connected dark masses and selective directional highlights"),)),
 "foliage":Profile(r"leaf|leaves|foliage|plant|flower|branch|petal","foliage leaves petals branch topology silhouette negative space","preserve visible plant silhouette and major overlaps",
  (option("foliage_groups",r"overlap|group|mass|negative space|silhouette","group visible plant forms into coherent masses; preserve observed gaps and overlap"),)),
 "text":Profile(r"letter|text|label|inscription|typography","legible lettering label partial text no reconstruction","preserve only source-legible characters",
  (option("text_legibility",r"legib|character|letter|blur|reconstruct","preserve only source-legible characters; do not complete missing lettering"),)),
 "object":Profile(r"object|silhouette|geometry|occlusion","object silhouette geometry proportions observed overlap","retain silhouette, proportions and observed overlap",
  (option("object_geometry",r"geometry|overlap|silhouette","retain source-supported silhouette, proportions and observed overlaps; simplify secondary texture"),)),
}

def choose_profile(region,fact):
    t=fact.casefold()
    has=lambda pattern: bool(re.search(pattern,t))
    if region=="facial hair" and has(r"\bwhite\b"):return "white_hair"
    if region=="hat" and "cowboy hat" in t:return "cowboy_hat"
    if region=="clothing" and has(r"\b(light|white|pale)\b"):return "light_fabric"
    if region=="object":
        if has(r"\b(?:eyeglasses|spectacles|sunglasses)\b") or has(r"\b(?:wearing|frame|lens)\b.*\bglasses\b"):return "eyewear"
        vessel=has(r"\b(?:glass|tumbler|goblet|glassware|vessel)\b") and not has(r"\b(?:eyeglass|glasses)\b")
        if vessel:
            if has(r"\bice\b") and not has(r"\b(?:no|without) ice\b"):return "ice"
            if has(r"\b(?:liquid|contents|contains|water|whiske?y)\b"):return "liquid"
            return "glass"
        if has(r"\b(?:lettering|text|inscription|label)\b"):return "text"
        if has(r"\b(?:metal|metallic|steel|chrome|brass|copper|aluminum|aluminium)\b"):return "metal"
        if has(r"\b(?:leaf|leaves|foliage|plant|flower|branches|petals)\b"):return "foliage"
    return region.replace(" ","_")

def instructional_imports(docs):
    """Screen obvious navigation/exam/illustrative material out of reference ranking.
    This is a conservative heading heuristic, not a general truth validator.
    For known lesson layouts, use just the instructional portion of a passage.
    """
    blocked_pages=set()
    structured_pages=set()
    navigation=re.compile(r"\btable of contents\b|\bCONTENTS THE ICON DOCTRINE\b|\bDIAGNOSTIC CASEBOOK\b|\bHYPOTHETICAL EXAMPLES\b|\bEXAMINATION PAPER\b|\bANSWER KEY\b",re.I)
    def group(doc):
        return (doc.id.rsplit("-",1)[0],doc.page)
    for doc in docs:
        if doc.page is None:continue
        if navigation.search(doc.advice):
            blocked_pages.add(group(doc))
        if "STUDIO APPLICATION" in doc.advice and re.search(r"\bDOCTRINE\b",doc.advice):
            structured_pages.add(group(doc))
    for doc in docs:
        body=doc.advice
        title=doc.title
        if group(doc) in blocked_pages:continue
        if doc.page is None and navigation.search(body):continue
        if group(doc) in structured_pages:
            if "STUDIO APPLICATION" not in body or "DOCTRINE" not in body:continue
            before,after=body.split("STUDIO APPLICATION",1)
            heading=re.search(r"LESSON\s+\d+\s*•\s*[A-Z]+(?:\s+[A-Z]+)*\s+(.+?)\s+DOCTRINE\s",before)
            if heading:title=title.rstrip(" —")+" / "+heading.group(1)
            before=before.rsplit("DOCTRINE",1)[-1]
            body=before+" "+after
        elif re.search(r"(?i)^\s*(?:case study|answer key|exam(?:ination)?|quiz|practice exercise|worked example)\b",body):
            continue
        body=re.split(r"\b(?:FIGURE\s*[•:]|VERIFICATION|PRACTICAL EXERCISE|WORKED EXAMPLE|ANSWER KEY)\b",body,maxsplit=1)[0].strip()
        if body:yield replace(doc,title=title,advice=body)

def load_references(backstage):
    """Read enabled corpora and imported references, without embedding/model calls."""
    if backstage is None:return [],"no_library_context"
    from .. import knowing as k
    if (k.home(backstage)/"disabled").exists():return [],"disabled"
    volumes=k.search_volumes(backstage)
    if "doctrine" not in volumes:return [],"doctrine_disabled"
    docs=[d for v in volumes if v in ("doctrine","seeing","command") for d in k.corpus(v)]
    try:
        from ..librarian import approved_lessons
        docs+=instructional_imports(approved_lessons(backstage))
    except ImportError:pass
    return docs,"keyword"

def select(backstage,docs,profile):
    """Select an allowed alternate only when the retrieved text supports its concept.
    A source's words are never copied to the FLUX prompt; IDs identify the actual
    selected references, not unconsulted evidence."""
    from .. import knowing as k
    candidates=[]
    for doc in docs:
        text=doc.title+" "+doc.keywords+" "+doc.advice
        if not re.search(profile.topic,text,re.I):continue
        for opt in profile.options:
            if re.search(opt.cue,doc.advice,re.I):
                candidates.append((doc,opt));break
    if not candidates:return profile.fallback,None
    # Rank only applicable references; source-specific wording is never used as a query.
    ranked,_=k.rank(backstage,profile.query,[d for d,_ in candidates],semantic=False)
    bykey={(d.volume,d.id):o for d,o in candidates}
    if not ranked:return profile.fallback,None
    source,signals=ranked[0]
    # Let a closely relevant new textbook participate even when built-in entries
    # are ranked higher. A matching topic and supported concept remain required.
    for d,s in ranked:
        if d.volume=="imported" and s.get("fusion",0)>=signals.get("fusion",0)*.75:
            source,signals=d,s;break
    opt=bykey[(source.volume,source.id)]
    return opt.instruction,{"volume":source.volume,"id":source.id,"page":source.page,
        "title":source.title,"concept":opt.id,"keyword_rank":signals.get("keyword_rank"),
        "mode":"keyword","role":"selected controlled technique"}
