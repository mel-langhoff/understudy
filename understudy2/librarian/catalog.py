"""Non-destructive local classification/routing of original indexed passages.

Page groups and original chunk IDs remain unchanged. Only delivery excerpts are
trimmed. Classifier is a heading heuristic, not a factual reliability check.
"""
from collections import defaultdict
import re
VERSION="2.0"
TOPICS=("auto","glass","icon","art-nouveau","visual","command","general")
PURPOSES=("study","diagnostic","all")
STUDY={"theory","studio","general"}
STYLE_TOPICS={"icon","art-nouveau"}
def normalized(text):return re.sub(r"[^a-z0-9]+"," ",text.casefold()).strip()
def book_topic(title):
    s=normalized(title)
    if re.search(r"\b(?:art of frost|drem mel|glass engraving|glass etching|rotary tool)\b",s):return "glass"
    if "art nouveau" in s:return "art-nouveau"
    if "icon doctrine" in s or "icon style" in s:return "icon"
    if any(x in s for x in ("art of seeing","visual intelligence","visual perception")):return "visual"
    if any(x in s for x in ("art of command","art of execution","playbook","prompt engineering","model supervision","flux","lora")):return "command"
    return "general"

def infer_style(query):
    q=normalized(query)
    if "art nouveau" in q:return "art-nouveau"
    if re.search(r"\bicon\b",q):return "icon"
    return None

def infer_topic(query):
    q=normalized(query)
    if re.search(r"\b(?:dremel|burrs?|rotary tool|frosting|glass engraving|glass etching|mark width|stencil transfer|engraving pressure)\b",q):return "glass"
    if "art nouveau" in q:return "art-nouveau"
    if re.search(r"\bicon\b",q):return "icon"
    if re.search(r"\b(?:flux|lora|denoise|sampler|cfg|prompt engineering|checkpoint)\b",q):return "command"
    if re.search(r"\b(?:glass|ceramic|frost|pint|engraving scale|engraving size)\b",q):return "glass"
    if re.search(r"\b(?:anatomy|facial|likeness|pose|occlusion|observation|landmark|inference)\b",q):return "visual"
    return "general"

def classify_group(rows):
    """Classify using the initial header, not arbitrary mentions elsewhere."""
    first=rows[0]
    header=first["body"][:420]
    chapter=normalized(first.get("chapter",""))
    lead=normalized(header)
    # Table of contents may mention every other section type.
    if chapter in ("cover","title","contents","table of contents","abstract","abstract scope","methodology") or re.search(r"\b(?:table of contents|contents dissertation map|abstract scope|title understudy advanced artistic reference|reading protocol how to study the doctrine)\b",lead):return "frontmatter"
    # Whole-page/section markers exclude continuation chunks too.
    if re.match(r"^(?:diagnostics?|cases?|casebook|examples?|worked examples?)(?:\b|$)",chapter):return "diagnostic"
    if re.search(r"\b(?:diagnostic casebook|hypothetical examples|diagnostic application|visual case|worked engraving analysis|worked example|case study)\b",lead) and not ("lesson " in lead and " doctrine " in lead):
        return "diagnostic"
    if chapter in ("references","bibliography","references and provenance","glossary") or re.search(r"\b(?:references provenance|source notes and bibliography|glossary key terminology)\b",lead) or re.match(r"^(references|bibliography|glossary)(\b|$)",lead):return "reference"
    if re.search(r"\b(?:answer key|assessment answers|examination closed reference|closed reference practice)\b",lead) or re.match(r"^(?:examination|exam|quiz|practice exercise|exercises)(\b|$)",chapter or lead):return "exercise"
    if chapter in ("cover","title","contents","table of contents","abstract","abstract scope","methodology") or re.search(r"\b(?:table of contents|contents dissertation map|abstract scope|title understudy advanced artistic reference|reading protocol how to study the doctrine)\b",lead):return "frontmatter"
    if re.search(r"\bmethodology evidence safety and research boundaries\b",lead):return "frontmatter"
    if re.search(r"\bappendix [a-z0-9]+\b",chapter) or re.search(r"\bappendix [a-z0-9]+\b",lead[:150]):return "appendix"
    if re.search(r"\b(?:studio method|practice protocol)\b",lead[:240]):return "studio"
    if re.search(r"\b(?:lesson \d+|theory)\b",lead[:230]) and (" doctrine " in lead or " theory " in lead):return "theory"
    return "general"

# All caps headings avoid suppressing a normal sentence that merely mentions an example.
TAIL=re.compile(r"\b(?:PRACTICAL EXERCISE|INDEPENDENT STUDIO/RESEARCH EXERCISE|INDEPENDENT EXERCISE|WORKED EXAMPLE|OBSERVED SCENARIO|HYPOTHETICAL EXAMPLES|MODEL RESPONSE|ANSWER KEY|SCHEMATIC PLATE\s*[•:]|FIGURE\s*[•:]|VERIFICATION\s+(?=[A-Z][a-z]))")
def clean_start(text,kind,chapter,first):
    if not first:return text
    if kind=="theory":
        lesson=re.search(r"\bLESSON\s+\d+.*?\bDOCTRINE\s+",text)
        if lesson:return text[lesson.end():].strip()
        if chapter and chapter!="Cover":
            label=re.sub(r"^\d+\s+","",chapter)
            x=text.find(label)
            if x>=0:return text[x+len(label):].strip()
    if kind=="studio":
        m=re.search(r"\b01\s*/\s*(?=[A-Z]{2,})",text)
        if m:return text[m.start():].strip()
    return text

def label_for(row,first):
    chapter=row.get("chapter","")
    if chapter and chapter!="Cover":return chapter
    m=re.search(r"LESSON\s+\d+\s*•\s*[A-Z]+(?:\s+[A-Z]+)*\s+(.+?)\s+DOCTRINE\s",first["body"])
    return m.group(1).strip() if m else chapter

def classify(rows):
    groups=defaultdict(list)
    # Existing PDF pages are grouped by book/page. Markdown section headings
    # are grouped by book/chapter; unsectioned text has only chunk-level cues.
    for r in rows:
        gid=(r["book_id"],r["page"] if r["page"] is not None else (r["chapter"] or r["id"]))
        groups[gid].append(r)
    result={}
    for group in groups.values():
        group_kind=classify_group(group)
        ending=False
        for i,r in enumerate(group):
            kind=group_kind;excerpt=""
            if kind in STUDY and not ending:
                # Prior artist-written concise advice is retained when this page
                # is eligible; it does not override exclusion of a case/exam page.
                text=r.get("advice") or r["body"]
                cut=TAIL.search(text)
                if cut:
                    text=text[:cut.start()].strip();ending=True
                text=clean_start(text,kind,r.get("chapter",""),i==0)
                # Footer is not meaningful lesson content.
                text=re.sub(r"\s+(?:THE (?:ICON|ART NOUVEAU) DOCTRINE\s*•\s*EDUCATIONAL REFERENCE|PRACTICE-LED DISSERTATION\s*/\s*GLASS ENGRAVING)\s+\d{3}\s*/\s*\d{3}\s*$","",text).strip()
                if text:excerpt=text
                else:kind="exercise" if ending else "frontmatter"
            elif kind in STUDY:
                kind="exercise"
            result[r["id"]]={**r,"topic":book_topic(r["title"]),"passage_type":kind,"study_excerpt":excerpt,
                             "live_eligible":bool(excerpt),"lesson_title":label_for(r,group[0])}
    return [result[r["id"]] for r in rows]

def select(rows,purpose="study",topic="general",style=None,include_disabled=False):
    if purpose not in PURPOSES:raise ValueError("Unknown search purpose")
    if topic not in TOPICS or topic=="auto":raise ValueError("Resolve topic before selecting")
    for r in rows:
        if not include_disabled and not r["enabled"]:continue
        if purpose=="study" and not r["live_eligible"]:continue
        if purpose=="diagnostic" and r["passage_type"]!="diagnostic":continue
        if style in STYLE_TOPICS and r["topic"] in STYLE_TOPICS and r["topic"]!=style:continue
        yield r

def factor(row,topic):
    if not row or topic=="general":return 1.0
    t=row["topic"]
    if t==topic:return 1.65
    if t=="general":return 1.0
    if topic in STYLE_TOPICS and t=="visual":return 1.1
    if topic=="glass" and t=="visual":return 1.0
    if t in STYLE_TOPICS and topic in STYLE_TOPICS:return .60
    return .82

def rerank(ranked,rows,topic):
    """Boost relevant subject without fabricating hits or altering the RRF signal."""
    out=[]
    for doc,signals in ranked:
        r=rows.get(doc.id)
        weight=factor(r,topic)
        out.append((doc,{**signals,"routing_factor":weight,"routed_score":round(signals["fusion"]*weight,6)}))
    return sorted(out,key=lambda x:-x[1]["routed_score"])
