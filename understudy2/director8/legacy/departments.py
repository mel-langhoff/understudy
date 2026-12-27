"""Existing Makeup CLI and read-only Casting registry. No implicit promotion."""
import os,subprocess,json,time
from pathlib import Path
from .bridge import OFFLINE
def makeup(root,source,base,donor,faces,out):
    root=Path(root)
    exe=root/".venv/Scripts/python.exe"
    model=root/"models/face_landmarker.task"
    if not exe.is_file() or not model.is_file() or not (root/"makeup_department/workflow_cli.py").is_file():
        raise ValueError("Makeup Department environment or face_landmarker.task missing")
    if len(faces)!=3 or any(type(v)is not int or v<1 for v in faces):raise ValueError("Three positive face numbers required")
    args=[str(exe),"-m","makeup_department.workflow_cli","refine",str(source),str(base),str(donor),"--faces",*map(str,faces),"--model",str(model),"--out",str(out),"--binary"]
    result=subprocess.run(args,cwd=root,env={**os.environ,**OFFLINE},capture_output=True,text=True,encoding="utf8",errors="replace",timeout=300)
    if result.returncode:raise RuntimeError(result.stderr[-3000:] or result.stdout[-3000:])
    p=Path(out)/"refined.png"
    if not p.is_file():raise RuntimeError("Makeup returned no refined artifact")
    return p
def casting_summary(registry):
    p=Path(registry)
    if not p.is_file():return {"available":False}
    d=json.loads(p.read_text("utf-8-sig"))
    return {"available":True,"active":d.get("active",{}),"registered_count":len(d.get("models",{})),
            "note":"Read-only; Casting installed names are not assumed to be Education adapter IDs."}
