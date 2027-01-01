"""Local SAM 2.1 inference only; no model downloads or GPU initialization."""
import os, sys, json, math
from pathlib import Path

CONFIGS = {
    "sam2.1_hiera_base_plus.safetensors": "configs/sam2.1/sam2.1_hiera_b+.yaml",
    "sam2.1_hiera_large.safetensors": "configs/sam2.1/sam2.1_hiera_l.yaml",
}

def main(request, output):
    os.environ.update(CUDA_VISIBLE_DEVICES="", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    import numpy as np
    import torch
    from PIL import Image
    from safetensors.torch import load_file
    from sam2.build_sam import build_sam2
    from sam2.sam2_image_predictor import SAM2ImagePredictor
    torch.set_num_threads(min(4, os.cpu_count() or 2))
    req = json.loads(Path(request).read_text(encoding="utf-8"))
    checkpoint = Path(req["checkpoint"])
    model = build_sam2(CONFIGS[checkpoint.name], ckpt_path=None, device="cpu", apply_postprocessing=False)
    weights = load_file(str(checkpoint), device="cpu")
    if weights and all(k.startswith("model.") for k in weights):
        weights = {k[6:]: v for k,v in weights.items()}
    model.load_state_dict(weights, strict=True)
    del weights
    from unittest.mock import patch
    with patch.object(torch.jit, "script", side_effect=lambda module: module, create=True):
        predictor = SAM2ImagePredictor(model)
    with Image.open(req["image"]) as im:
        image = np.array(im.convert("RGB"))
    box = np.array(req["box"], dtype=np.float32)
    with torch.inference_mode():
        predictor.set_image(image)
        masks, scores, _ = predictor.predict(box=box, multimask_output=True)
    if not len(masks) or len(masks) != len(scores):
        raise RuntimeError("SAM returned no usable mask candidates")
    out = Path(output)
    results = []
    for i, (mask, score) in enumerate(zip(masks, scores)):
        if mask.shape != image.shape[:2] or not math.isfinite(float(score)):
            raise RuntimeError("Invalid mask shape or score")
        binary = (mask > 0).astype(np.uint8) * 255
        if not binary.any() or binary.all():
            continue
        name = f"mask-{i}.png"
        Image.fromarray(binary).save(out / name)
        results.append({"filename": name, "predicted_iou": float(score), "coverage": float((binary > 0).mean())})
    if not results:
        raise RuntimeError("No nonempty, non-full mask candidates")
    results.sort(key=lambda r: r["predicted_iou"], reverse=True)
    (out / "result.json").write_text(json.dumps({"candidates": results, "torch": torch.__version__}, allow_nan=False), encoding="utf-8")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
