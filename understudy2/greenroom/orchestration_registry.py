"""Casting Director: declarative capability contracts, never inferred runtime success."""
from pathlib import Path
from dataclasses import dataclass

@dataclass(frozen=True)
class Model:
    id: str
    name: str
    role: str
    capabilities: tuple
    adapter: str
    tags: tuple = ()
    assets: tuple = () # Each group needs one exact basename; alternatives are separated by |
    origin: str = "planned"
    notes: str = ""

# Full reconstructed roster; MODEL ASSET presence is not execution readiness.
MODELS=(
 Model("gemma4","Gemma 3 4B","Director / local examiner",("text","vision"),"ollama",("gemma3:4b",),origin="previously used locally"),
 Model("gemma27","Gemma 3 27B","Director / chair",("text","vision"),"ollama",("gemma3:27b",),origin="previously used via Empire"),
 Model("qwen_text","Qwen3 8B","Text planner",("text",),"ollama",("qwen3:8b",),origin="previously reported local"),
 Model("qwen_vl","Qwen3-VL 8B","Independent visual examiner",("text","vision"),"ollama",("qwen3-vl:8b-instruct","qwen3-vl:8b-instruct-q4_K_M","qwen3-vl:8b"),("Qwen3VL-8B-Instruct-Q4_K_M.gguf","mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf"),"download proposed","GGUF + projector need a compatible runtime registration; no automatic import."),
 Model("bge","BGE Small EN v1.5","Knowledge retrieval",("embedding",),"existing",assets=("model_optimized.onnx|model.onnx",),origin="previously used by Knowing",notes="Existing FastEmbed/Knowing handles this; generic ONNX filenames are not sufficient to verify BGE."),
 Model("mage","Mage-Flow-Edit Turbo","Illustration / editing",("image-edit",),"studio",assets=("mage_flow_edit_turbo_int8_convrot.safetensors","mage_flow_vae_bf16.safetensors","qwen3vl_4b_int8_convrot.safetensors|qwen3vl_4b_bf16.safetensors"),origin="existing Studio workflow"),
 Model("klein2","FLUX.2 Klein 4B FP8","Illustration / editing",("image-edit",),"studio",assets=("flux-2-klein-4b-fp8.safetensors","flux2-vae.safetensors","qwen_3_4b.safetensors"),origin="existing Studio workflow"),
 Model("klein3","FLUX.3 Image Klein Base INT8","Icon stencil / LoRA",("image-edit",),"studio",assets=("flux3-image-klein-base-int8-convrot.safetensors","qwen3vl_4b_int8_convrot.safetensors","flux2-vae.safetensors","understudy-57babies-native-36ed2e5309715381.safetensors"),origin="existing Icon workflow",notes="Engine may use other approved Icon/Art Nouveau adapters; listed default from recovered Gold engine."),
 Model("qwen2511","Qwen-Image-Edit-2511 INT8","Image editing",("image-edit",),"planned",assets=("qwen_image_edit_2511_int8_convrot.safetensors","qwen_2.5_vl_7b_fp8_scaled.safetensors","qwen_image_vae.safetensors"),origin="download completed (user log)",notes="Optional Lightning LoRA not required for ordinary inference."),
 Model("qwen2512","Qwen-Image-2512 FP8","Structural illustration",("image-generate",),"planned",assets=("qwen_image_2512_fp8_e4m3fn.safetensors","qwen_2.5_vl_7b_fp8_scaled.safetensors","qwen_image_vae.safetensors"),origin="download proposed"),
 Model("union","Qwen-Image-2512 Fun Union 2602","Structural conditioning",("control",),"planned",assets=("Qwen-Image-2512-Fun-Controlnet-Union-2602.safetensors",),origin="download proposed",notes="Requires 2512 base + control map and compatible workflow. Not a standalone generator or verified 2511 adapter."),
 Model("depth","Depth Anything V2 Small","Relative depth maps",("depth",),"planned",assets=("depth_anything_v2_vits.pth",),origin="download proposed"),
 Model("dwpose","DWPose","Pose / landmarks",("pose",),"planned",assets=("dw-ll_ucoco_384.onnx","yolox_l.onnx"),origin="download proposed"),
 Model("yolox","YOLOX L","Person detector (DWPose dependency)",("detect",),"planned",assets=("yolox_l.onnx",),origin="download proposed"),
 Model("hed","HED","Soft edges",("edges",),"planned",assets=("ControlNetHED.pth",),origin="download proposed"),
 Model("lineart","Lineart annotator","Contour extraction",("edges",),"planned",assets=("sk_model.pth",),origin="download proposed"),
 Model("esrgan","Real-ESRGAN x4plus","Upscaling",("upscale",),"planned",assets=("RealESRGAN_x4plus.pth",),origin="download completed (user log)"),
 Model("sam_base","SAM 2.1 Base Plus","Segmentation / masks",("segment",),"planned",assets=("sam2.1_hiera_base_plus.safetensors",),origin="download proposed"),
 Model("sam_large","SAM 2.1 Large","Segmentation / masks",("segment",),"planned",assets=("sam2.1_hiera_large.safetensors",),origin="download proposed"),
 Model("florence","Florence-2 Large FT","Caption / grounding / OCR",("caption","detect","ocr"),"perception",assets=("florence2/large-ft/model.safetensors","florence2/large-ft/config.json","florence2/large-ft/tokenizer.json","florence2/large-ft/preprocessor_config.json","florence2/large-ft/processor_config.json","florence2/large-ft/generation_config.json","florence2/large-ft/merges.txt","florence2/large-ft/vocab.json","florence2/large-ft/tokenizer_config.json","florence2/large-ft/special_tokens_map.json","florence2/large-ft/added_tokens.json"),origin="download proposed"),
 Model("paddleocr","PaddleOCR (variant TBD)","Text detection / OCR",("ocr",),"planned",notes="Choose exact detector, recognizer and supported runtime before download."),
 Model("groundingdino","Grounding DINO (variant TBD)","Text-guided boxes",("detect",),"planned",notes="Choose variant and matching configuration."),
 Model("lama","LaMa (variant TBD)","Masked removal / inpainting",("inpaint",),"planned",notes="Requires mask and compatible checkpoint/runtime."),
 Model("clip","CLIP (variant TBD)","Image/text similarity",("similarity",),"planned",notes="Not a likeness or artistic quality verdict."),
 Model("dinov2","DINOv2 (variant TBD)","Visual feature comparison",("similarity",),"planned",notes="Not identity verification or proof of quality."),
 Model("supir","SUPIR (variant TBD)","Photo restoration",("restore",),"planned",notes="SDXL-based pipeline; license and dependencies need verification. May invent details.")
)
BY_ID={m.id:m for m in MODELS}
# Supporting checkpoints are tracked separately, not claimed independent callable models.
SUPPORT=(
 ("Qwen 2511 Lightning 4-step LoRA","Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors"),
 ("Qwen shared encoder","qwen_2.5_vl_7b_fp8_scaled.safetensors"),
 ("Qwen Image VAE","qwen_image_vae.safetensors"),
 ("FLUX 2 / 3 VAE","flux2-vae.safetensors"),
 ("Klein 4B encoder","qwen_3_4b.safetensors"),
 ("FLUX3 / Mage vision encoder","qwen3vl_4b_int8_convrot.safetensors"),
 ("Mage VAE","mage_flow_vae_bf16.safetensors"),
 ("FLUX3 prompt upsampler","qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors"),
 ("Gold default LoRA","understudy-57babies-native-36ed2e5309715381.safetensors"),
 ("Alternate Babies native LoRA","understudy-57babies-native-05ffe1e9c657ef64.safetensors"),
 ("Legacy SD1.5 checkpoint (not a current engine)","v1-5-pruned-emaonly.safetensors"),
 ("Legacy SD1.5 Canny (not FLUX compatible)","control_v11p_sd15_canny_fp16.safetensors"),
 ("Legacy SD1.5 Lineart (not FLUX compatible)","control_v11p_sd15_lineart_fp16.safetensors"),
 ("Legacy SD1.5 LoRA","understudy_20261219_183819_183228_sd15.safetensors"),
 ("Qwen-VL GGUF","Qwen3VL-8B-Instruct-Q4_K_M.gguf"),
 ("Qwen-VL projector","mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf"),
)
DEFAULT_STAGE=Path.home()/"Downloads/Alphonse-Expansion/models"

def inventory(root):
    root=Path(root).expanduser()
    items=set()
    if root.is_dir():
        for p in root.rglob("*"):
            try:
                if p.is_file() and p.stat().st_size>0:
                    items.add(p.relative_to(root).as_posix());items.add(p.name)
            except OSError:pass
            if len(items)>30000:break
    return items

def matches(group,files):
    return any(name in files for name in group.split("|"))

def stage_status(model,files):
    if model.id=="bge":return "Existing Knowing; not probed"
    if not model.assets:return "Variant not specified" if model.adapter=="planned" else "Not applicable"
    count=sum(matches(x,files) for x in model.assets)
    if count==len(model.assets):return "All named files present (unverified)"
    if count:return f"Partial files {count}/{len(model.assets)}"
    return "Not found in selected staging folder"
