"""Isolated, local-only Florence-2 inference. No remote model code or downloads."""
import json,os,sys
from pathlib import Path

def main(request_path,result_path):
    os.environ["HF_HUB_OFFLINE"]="1";os.environ["TRANSFORMERS_OFFLINE"]="1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1";os.environ["CUDA_VISIBLE_DEVICES"]=""
    req=json.loads(Path(request_path).read_text(encoding="utf-8"))
    import torch
    from PIL import Image
    from transformers import AutoProcessor, Florence2ForConditionalGeneration
    torch.set_num_threads(min(4,os.cpu_count() or 2))
    folder=Path(req["model"])
    processor=AutoProcessor.from_pretrained(str(folder),local_files_only=True,trust_remote_code=False)
    model,info=Florence2ForConditionalGeneration.from_pretrained(str(folder),local_files_only=True,trust_remote_code=False,use_safetensors=True,dtype=torch.float32,output_loading_info=True)
    problems={k:info.get(k) for k in ("missing_keys","unexpected_keys","mismatched_keys","error_msgs") if info.get(k)}
    if problems:raise RuntimeError("Checkpoint is not fully compatible with the native Florence implementation: "+str(problems)[:1800])
    model.eval()
    task=req["task"];query=req["query"]
    prompt=task+(query if task=="<OPEN_VOCABULARY_DETECTION>" else "")
    results=[]
    for entry in req["images"]:
        with Image.open(entry["path"]) as im:im=im.convert("RGB")
        inputs=processor(text=prompt,images=im,return_tensors="pt")
        with torch.inference_mode():
            ids=model.generate(**inputs,max_new_tokens=512,num_beams=2,do_sample=False)
        raw=processor.batch_decode(ids,skip_special_tokens=False)[0]
        if not raw.strip():raise RuntimeError("Empty Florence output")
        parsed=processor.post_process_generation(raw,task=task,image_size=im.size)
        if not isinstance(parsed,dict) or task not in parsed:raise RuntimeError("Florence output did not parse for "+task)
        results.append({"role":entry["role"],"dimensions":list(im.size),"raw":raw,"parsed":parsed})
    payload={"model":"Florence-2 Large FT","runtime":"Transformers native CPU","torch":torch.__version__,"results":results}
    Path(result_path).write_text(json.dumps(payload,ensure_ascii=False,allow_nan=False),encoding="utf-8")

if __name__=="__main__":
    main(sys.argv[1],sys.argv[2])
