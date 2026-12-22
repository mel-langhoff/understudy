"""Select ONLY installed local FLUX checkpoints and opt-in LoRA adapters."""
from pathlib import Path
from .storage import home, write_json, read_json

COMFY = Path(__file__).resolve().parents[3] / "ComfyUI_windows_portable" / "ComfyUI"
DEFAULT = {"checkpoint": "", "lora": "", "strength": 0.65, "steps": 20, "megapixels": 0.4}

def inventory(comfy=COMFY):
    def files(folder):
        root = Path(comfy) / "models" / folder
        return sorted(p.relative_to(root).as_posix() for p in root.rglob("*.safetensors")
                      if p.is_file())
    return {"checkpoint": [n for n in files("diffusion_models") if "flux3" in n.lower() or "flux-3" in n.lower()],
            "lora": files("loras"), "clip": files("text_encoders"), "vae": files("vae")}

def validate(data, comfy=COMFY):
    result = dict(DEFAULT)
    result.update({k: data[k] for k in DEFAULT if k in data})
    known = inventory(comfy)
    for key in ("checkpoint", "lora"):
        if result[key] and result[key] not in known[key]:
            raise ValueError(f"Selected {key} is not installed: {result[key]}")
    result["strength"] = float(result["strength"])
    result["steps"] = int(result["steps"])
    result["megapixels"] = float(result["megapixels"])
    if not (0 <= result["strength"] <= 1.5 and 1 <= result["steps"] <= 50
            and 0.1 <= result["megapixels"] <= 1):
        raise ValueError("Model settings out of range.")
    return result

def settings():
    path = home() / "model-settings.json"
    return validate(read_json(path)) if path.is_file() else dict(DEFAULT)

def save_settings(data):
    write_json(home() / "model-settings.json", validate(data))


def import_adapter(path, comfy=COMFY):
    """Copy a structurally valid adapter, never overwrite an existing model.

    Header inspection cannot prove architectural compatibility.
    """
    import json, struct, shutil
    from tempfile import NamedTemporaryFile
    path=Path(path)
    if path.suffix.lower()!=".safetensors" or not path.is_file():
        raise ValueError("Choose a safetensors adapter.")
    with path.open("rb") as f:
        raw=f.read(8)
        if len(raw)!=8:raise ValueError("Truncated safetensors file.")
        n=struct.unpack("<Q",raw)[0]
        if not 2<=n<=100_000_000:raise ValueError("Invalid tensor header size.")
        header=json.loads(f.read(n))
        payload=path.stat().st_size-8-n
    keys=[k for k in header if k!="__metadata__"]
    if not any("lora" in k.lower() for k in keys):
        raise ValueError("This file does not appear to contain LoRA adapter tensors.")
    if max((header[k]["data_offsets"][1] for k in keys),default=-1)!=payload:
        raise ValueError("Truncated or invalid tensor payload.")
    root=Path(comfy)/"models"/"loras"
    root.mkdir(parents=True,exist_ok=True)
    dest=root/path.name
    if dest.exists():
        if dest.resolve()==path.resolve():return path.name
        raise FileExistsError("An adapter with this filename is already installed. Rename the incoming adapter first.")
    with NamedTemporaryFile(dir=root,prefix=".import-",delete=False) as handle:temp=Path(handle.name)
    try:
        shutil.copy2(path,temp)
        # Copy from temporary file to exclusive target; no overwrite on collision.
        with dest.open("xb") as output:
            try:
                with temp.open("rb") as inp:shutil.copyfileobj(inp,output)
            except Exception:
                output.close();dest.unlink(missing_ok=True);raise
    finally:temp.unlink(missing_ok=True)
    return dest.relative_to(root).as_posix()
