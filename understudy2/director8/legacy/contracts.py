import json
TOOLS=("birefnet","dexined","id-contour","id-sketch","id-anime","traditional","pidinet","bisenet","depth","sam")
PROFILES=("portrait","animal","scene","general")
FINISH=("none","hybrid","binary")

def schema(fields):
    return {"type":"object","properties":fields,"required":list(fields),"additionalProperties":False}
def string(n):return {"type":"string","minLength":1,"maxLength":n}
def enumeration(vals):return {"type":"string","enum":list(vals)}
def plan_schema(available):
    return schema({"observations":string(700),"profile":enumeration(PROFILES),
       "specialists":{"type":"array","items":enumeration(available or ["traditional"]),"maxItems":3,"uniqueItems":True},
       "remove_background":{"type":"boolean"},"prompt":string(1200),"finish":enumeration(FINISH)})
GUIDANCE_SCHEMA=schema({"observations":string(1000),"prompt":string(1200)})
REVIEW_SCHEMA=schema({"likeness":{"type":"integer","minimum":0,"maximum":5},
 "structure":{"type":"integer","minimum":0,"maximum":5},"engraving":{"type":"integer","minimum":0,"maximum":5},
 "decision":enumeration(("keep","revise")),"reason":string(700),"revision":string(1000)})

def obj(raw,keys):
    def pairs(items):
        result={}
        for k,v in items:
            if k in result:raise ValueError("Duplicate structured-response key")
            result[k]=v
        return result
    if not isinstance(raw,str) or len(raw)>20000:raise ValueError("Invalid structured response")
    value=json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError("Nonfinite value")))
    if not isinstance(value,dict) or set(value)!=set(keys):raise ValueError("Unexpected structured-response fields")
    return value
def check_text(value,limit):
    if not isinstance(value,str) or not 1<=len(value.strip())<=limit:raise ValueError("Invalid model text")
def plan(raw,available):
    x=obj(raw,plan_schema(available)["required"])
    check_text(x["observations"],700);check_text(x["prompt"],1200)
    s=x["specialists"]
    if (not isinstance(s,list) or len(s)>3 or any(not isinstance(k,str) or k not in available for k in s)
            or len(s)!=len(set(s))):raise ValueError("Unapproved specialist selection")
    if x["profile"] not in PROFILES or x["finish"] not in FINISH or type(x["remove_background"]) is not bool:
        raise ValueError("Invalid plan option")
    if x["remove_background"] and "birefnet" not in s:raise ValueError("Background removal requires BiRefNet")
    return x
def guidance(raw):
    x=obj(raw,GUIDANCE_SCHEMA["required"])
    check_text(x["observations"],1000);check_text(x["prompt"],1200)
    return x
def review(raw):
    x=obj(raw,REVIEW_SCHEMA["required"])
    for k in ("likeness","structure","engraving"):
        if type(x[k]) is not int or not 0<=x[k]<=5:raise ValueError("Invalid rating")
    if x["decision"] not in ("keep","revise"):raise ValueError("Invalid review decision")
    check_text(x["reason"],700);check_text(x["revision"],1000)
    return x
