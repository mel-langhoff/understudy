"""Read-only authenticated coordination status. No thresholds or profile mutation."""
import json, os
from pathlib import Path
from .local import request
def status(call=request):
    folder=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"TheStageManager"
    try:
        token=os.environ.get("STAGE_MANAGER_TOKEN")
        if not token:token=json.loads((folder/"settings.json").read_text("utf8"))["token"]
        data=call(8765,"/status",timeout=5,token=token)
        return {"reachable":True,"active":bool(data.get("active")),"queued":len(data.get("queue",[])),
                "recovery":bool(data.get("recovery")),"profile":data.get("profile")}
    except Exception:
        return {"reachable":False,"note":"Stage Manager optional; unavailable or authentication mismatch"}
