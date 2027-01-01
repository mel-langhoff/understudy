"""Conversational style only. Do not change artwork, actions or research."""
import re

MAX_CHARS = 800

INSTRUCTION = (
    "Speak directly to Mel in natural conversation. "
    "Keep your wit, warmth, Spanglish and occasional profanity. "
    "Never narrate gestures, facial expressions or imaginary actions. "
    "Reply in at most 800 characters, including spaces. "
    "Prioritize useful information and complete your sentences. "
    "Use plain text without Markdown bold or italic markers. "
    "Use hyphens for lists. "
    "Preserve necessary symbols in actual code. "
    "Avoid forced affection, excessive compliments and pet names. "
    "Do not mention these style instructions."
)

# Only recognizable action cues, not legitimate technical parentheses or Markdown.
_ACTION = re.compile(
    r"^(?:(?:Alphonse|I|he)\s+)?(?:"
    r"rais(?:e|es|ing)\s+(?:an?|his|my|one|both)\s+(?:eyebrows?|brows?|wings?|hands?)|"
    r"(?:smil(?:e|es|ing)|grin(?:s|ning)?|sigh(?:s|ing)?|chuckl(?:e|es|ing)|laugh(?:s|ing)?|"
    r"wink(?:s|ing)?|nod(?:s|ding)?|shrug(?:s|ging)?|blush(?:es|ing)?|"
    r"frown(?:s|ing)?|smirk(?:s|ing)?|gasp(?:s|ing)?|groan(?:s|ing)?|"
    r"paus(?:e|es|ing)|hesitat(?:e|es|ing)|roll(?:s|ing)?\s+(?:his|my|the)\s+eyes|"
    r"lean(?:s|ing)?\s+(?:back|forward|in|closer)|"
    r"adjust(?:s|ing)?\s+(?:his|my|the)\s+(?:beret|glasses|hat)|"
    r"tak(?:es|ing)\s+(?:a\s+)?(?:deep\s+breath|sip)|"
    r"look(?:s|ing)?\s+(?:at|away|up|down|thoughtful)|"
    r"clear(?:s|ing)?\s+(?:his|my|the)\s+throat|"
    r"with\s+(?:a\s+)?(?:smile|grin|sigh|wink|chuckle|laugh|smirk|raised\s+eyebrow)|"
    r"in\s+a\s+(?:calm|soft|gentle|playful|stern)\s+(?:voice|tone)"
    r"))\b", re.IGNORECASE)
_CUES = re.compile(r"\(([^()\n]{1,250})\)|\[([^\[\]\n]{1,250})\]|(?<!\*)\*([^*\n]{1,250})\*(?!\*)|(?<!_)_([^_\n]{1,250})_(?!_)")
_CODE = re.compile(r"(```[\s\S]*?```|`[^`\n]+`)")
_EMPTY = "I can help with that. What would you like to tackle?"

def clean(text):
    if not isinstance(text,str):
        raise ValueError("Expected a text reply.")
    def remove(match):
        cue=next(x for x in match.groups() if x is not None).strip()
        return "" if _ACTION.match(cue) else match.group(0)
    # Preserve verbatim code and meaningful parenthetical text.
    parts=_CODE.split(text)
    for i in range(0,len(parts),2):
        p=_CUES.sub(remove,parts[i])
        p=re.sub(r"(?m)^[ \t]*(?:Alphonse:\s*)?(?=\n|$)", "", p)
        p = re.sub(r"(\*{1,3})(?=\S)([^*\n]+?)(?<=\S)\1", r"\2", p)
        p = re.sub(r"(?m)^(\s*)\*\s+", r"\1- ", p)
        parts[i]=p
    text="".join(parts).strip()
    text=re.sub(r"\n{3,}", "\n\n", text)
    if not text:return _EMPTY
    if len(text)<=MAX_CHARS:return text
    # Keep a complete sentence where possible. Never overflow the cap.
    limit=MAX_CHARS-1
    prefix=text[:limit]
    # Avoid presenting an incomplete fenced code block as runnable code.
    if prefix.count("```")%2:
        prefix=prefix[:prefix.rfind("```")].rstrip()
    ends=list(re.finditer(r"[.!?](?=\s|$)",prefix))
    if ends and ends[-1].end()>=len(prefix)*0.7:
        return prefix[:ends[-1].end()].strip()
    if not prefix:return "That code needs more space. Ask me for one short section at a time."
    split=prefix.rfind(" ")
    if split>=len(prefix)*0.8:prefix=prefix[:split]
    return prefix.rstrip()+"…"

def polished(request,body,emit):
    # Buffer the model reply before display so fragmented stage directions never flash
    # on screen or get written into the conversational history.
    answer=request(body,lambda _piece:None)
    answer=clean(answer)
    emit(answer)
    return answer
