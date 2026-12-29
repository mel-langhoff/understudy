"""Small, read-only bridge to the user's installed Understudy code."""
from pathlib import Path
from types import SimpleNamespace
import importlib
import inspect
import os
import sys
import socket
import subprocess
import uuid
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
UNDERSTUDY = ROOT
COMFY = ROOT.parent / "ComfyUI_windows_portable"
HOME = Path.home() / ".57babies"
ENGINE_PORT = 8188

def load_costumes(root=UNDERSTUDY):
    root = Path(root).resolve()
    target = root / "understudy2" / "costumes" / "wardrobe4_ui.py"
    if not target.is_file():
        raise FileNotFoundError(f"Existing Costume Department not found: {target}")
    sys.dont_write_bytecode = True
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    mod = importlib.import_module("understudy2.costumes.wardrobe4_ui")
    if Path(mod.__file__).resolve() != target.resolve():
        raise RuntimeError("A different Understudy installation is already imported.")
    cls = mod.Designer
    signature = inspect.signature(cls)
    if "studio" not in signature.parameters or "home" not in signature.parameters:
        raise RuntimeError("Installed Costume Department has an unsupported constructor.")
    return mod

def load_photo(path):
    with Image.open(path) as source:
        source = ImageOps.exif_transpose(source)
        rgba = source.convert("RGBA")
        rgb = Image.new("RGB", rgba.size, "white")
        rgb.paste(rgba, mask=rgba.getchannel("A"))
        return rgb

def project_for(image):
    return SimpleNamespace(photo=image.copy(), isolated_photo=None, use_isolated=False)

def save_export(image, home=HOME):
    """Publish an independent PNG; do not change either app's working artwork."""
    out = Path(home) / "exports"
    out.mkdir(parents=True, exist_ok=True)
    path = out / ("57babies-" + uuid.uuid4().hex + ".png")
    with path.open("xb") as f:
        try:
            image.save(f, format="PNG")
        except BaseException:
            f.close()
            path.unlink(missing_ok=True)
            raise
    return path

def port_open():
    try:
        with socket.create_connection(("127.0.0.1", ENGINE_PORT), timeout=.25):
            return True
    except OSError:
        return False

def start_comfy(root=COMFY):
    """Launch existing portable backend only; no downloads or model changes."""
    if port_open():
        return None
    root = Path(root)
    python = root / "python_embeded" / "python.exe"
    main = root / "ComfyUI" / "main.py"
    if not python.is_file() or not main.is_file():
        raise FileNotFoundError(f"ComfyUI portable not found at {root}")
    if os.name != "nt":
        raise RuntimeError("The portable launcher is Windows-only.")
    return subprocess.Popen([str(python), "-s", str(main),
                             "--windows-standalone-build", "--lowvram"],
                            cwd=root, creationflags=subprocess.CREATE_NEW_CONSOLE)

def style_names(mod):
    file = Path(mod.__file__).with_name("names.txt")
    items = file.read_text(encoding="utf8").splitlines()
    if len(items) != 57 or any(not s.strip() for s in items):
        raise ValueError("Expected 57 named styles in existing Costume Department.")
    return items
