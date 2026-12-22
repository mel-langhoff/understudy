"""Local-only metadata and snapshots. No project files are modified implicitly."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

def home():
    return Path(os.environ.get("UNDERSTUDY_DATA_DIR") or
                (Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "Understudy"))

def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf8", dir=path.parent,
                                prefix=".writing-", delete=False) as f:
            temp = Path(f.name)
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf8"))
