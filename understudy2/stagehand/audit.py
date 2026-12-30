"""Read-only CPU inspection of existing run artifacts. Metrics are descriptive,
not a visual likeness or style score; no generation or pixel modification."""
import hashlib,json
from pathlib import Path
from PIL import Image
import numpy as np

def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def read_json(path):return json.loads(path.read_text(encoding="utf-8-sig"))

def metrics(path):
    with Image.open(path) as im:
        a=np.asarray(im.convert("RGB"))
    gray=a.astype(np.float32).mean(axis=2)
    return {"size":[int(a.shape[1]),int(a.shape[0])],"black_fraction":round(float((gray<=5).mean()),5),
        "white_fraction":round(float((gray>=250).mean()),5),
        "intermediate_fraction":round(float(((gray>5)&(gray<250)).mean()),5),
        "non_binary_fraction":round(float((~((a==0).all(axis=2)|(a==255).all(axis=2))).mean()),5)}

def audit(folder):
    folder=Path(folder)
    r=read_json(folder/"report.json");w=read_json(folder/"workflow.json")
    st=r["settings"]
    nodes=[x.get("inputs",{}) for x in w.values() if x.get("class_type")=="KSampler"]
    # Validate the actual KSampler positive conditioning through ReferenceMultiLatent, not a stray text node.
    sampler=nodes[0] if len(nodes)==1 else {}
    pos=sampler.get("positive",[])
    ref=w.get(str(pos[0]),{}) if pos else {}
    if ref.get("class_type")=="ReferenceMultiLatent":pos=ref.get("inputs",{}).get("positive",[])
    text_node=w.get(str(pos[0]),{}) if pos else {}
    actual=text_node.get("inputs",{}).get("text") if text_node.get("class_type")=="CLIPTextEncode" else None
    lora_pointer=sampler.get("model",[])
    lora=w.get(str(lora_pointer[0]),{}) if lora_pointer else {}
    lora_in=lora.get("inputs",{})
    model_pointer=lora_in.get("model",[])
    model=w.get(str(model_pointer[0]),{}) if model_pointer else {}
    expected_model=r.get("model") or {}
    model_matches=(lora.get("class_type")=="UnderstudyStrictLoraV2" and
        model.get("class_type")=="UNETLoader" and
        lora_in.get("strength")==st.get("strength") and
        lora_in.get("lora_name")==expected_model.get("adapter") and
        model.get("inputs",{}).get("unet_name")==expected_model.get("base"))
    plan_data=None
    for receipt in sorted(folder.glob("director-34.*.json")):
        d=read_json(receipt)
        if isinstance(d.get("stagehand"),dict):plan_data=d["stagehand"];break
    result={"folder":str(folder),"source_sha256":sha(folder/"source.png") if (folder/"source.png").is_file() else None,
        "settings":{k:v for k,v in st.items() if k!="prompt_text"},
        "model":r.get("model"),"profile":plan_data.get("profile") if plan_data else None,
        "prompt_matches_workflow":actual is not None and actual==st.get("prompt_text"),
        "checkpoint_nodes_match_report":model_matches,
        "sampler_matches_report":bool(sampler) and all(sampler.get(k)==st.get(k) for k in ("seed","steps","cfg","denoise")),
        "raw":metrics(folder/"raw.png"),"proof":metrics(folder/"proof.png")}
    result["prompt_sha256"]=hashlib.sha256((st.get("prompt_text") or "").encode()).hexdigest()
    return result

def compare(a,b):
    x,y=audit(a),audit(b)
    changed=[k for k in sorted(set(x["settings"])|set(y["settings"])) if x["settings"].get(k)!=y["settings"].get(k)]
    if x["prompt_sha256"]!=y["prompt_sha256"]:changed.append("prompt")
    same_source=bool(x["source_sha256"] and x["source_sha256"]==y["source_sha256"])
    same_model=bool(x["model"] and x["model"]==y["model"])
    verified=all(z["prompt_matches_workflow"] and z["sampler_matches_report"] and z["checkpoint_nodes_match_report"] for z in (x,y))
    sizes=x["raw"]["size"]==y["raw"]["size"]
    return {"left":x,"right":y,"changed_controls":changed,"same_source":same_source,"same_checkpoint":same_model,
        "single_control_comparison":same_source and same_model and verified and sizes and len(changed)==1,
        "notes":"Compare face, clothing polarity, glass and likeness manually; these pixel statistics do not prove artistic quality or obedience."}
