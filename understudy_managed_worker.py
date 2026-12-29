"""Run the existing Backstage entry points inside a cooperative generation lease."""
import json
import os
import runpy
import sys
from datetime import datetime
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parent
BACKSTAGE = ROOT.parent / "backstage"
STAGE = ROOT.parent / "the_stage_manager"


def target_for(mode, args, backstage=BACKSTAGE):
    """Fail closed instead of executing an unexpected command unmanaged."""
    args = list(args)
    if args[:1] == ["-u"]:
        args.pop(0)
    backstage = Path(backstage).resolve()
    if mode == "single" and len(args) == 3 and Path(args[0]).resolve() == backstage / "understudy_generate.py" and args[1] == "--request":
        script = backstage / "understudy_generate.py"
        if not script.is_file() or not Path(args[2]).is_file():
            raise ValueError("Backstage script or generation request missing.")
        return str(script), args[1:], Path(args[2]).resolve().parent / "cancel"
    if mode == "lab" and args[:2] == ["-m", "stencil_lab.studio"] and (backstage / "stencil_lab/studio.py").is_file():
        return "stencil_lab.studio", args[2:], None
    raise ValueError("Unrecognized Backstage generation command. Use the original launcher until this integration is updated.")


def emit(mode, event, message):
    if mode == "single":
        print("UNDERSTUDY\t" + json.dumps({"event": event, "message": message}), flush=True)
    else:
        print(message, flush=True)


def notice(mode, message):
    # Durable local notice even when a successful dialog closes immediately.
    try:
        with (ROOT / "understudy-stage-manager.log").open("a", encoding="utf8") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')} {message}\n")
    except OSError:
        pass
    emit(mode, "status", message)


def idle():
    opener = build_opener(ProxyHandler({}))
    with opener.open("http://127.0.0.1:8188/queue", timeout=5) as response:
        data = json.load(response)
    return data["queue_running"] == [] and data["queue_pending"] == []


def run_original(mode, target, args):
    old_argv, old_path = sys.argv[:], sys.path[:]
    try:
        sys.argv = [target, *args]
        sys.path.insert(0, str(Path.cwd()))
        if mode == "single":
            runpy.run_path(target, run_name="__main__")
        else:
            runpy.run_module(target, run_name="__main__", alter_sys=True)
        return 0
    except SystemExit as exc:
        if exc.code is None:
            return 0
        if isinstance(exc.code, int):
            return exc.code
        print(str(exc.code), file=sys.stderr)
        return 1
    finally:
        sys.argv[:] = old_argv
        sys.path[:] = old_path


def managed(mode, args, client_factory=None, runner=run_original, idle_check=idle, backstage=BACKSTAGE):
    try:
        if Path.cwd().resolve() != Path(backstage).resolve():
            raise ValueError("Expected Backstage working directory.")
        target, original, cancel = target_for(mode, args, backstage)
        if cancel is not None and cancel.exists():
            emit(mode, "cancelled", "Cancelled before requesting GPU access.")
            return 0
        if client_factory is None:
            sys.path.insert(0, str(STAGE))
            from the_stage_manager.client import StageManagerClient
            client_factory = StageManagerClient
        client = client_factory()
        emit(mode, "status", "Stage Manager: checking RAM, VRAM and local services…")
        job = client.acquire("Understudy", "generation", wait=0)
        job_id = job["id"]
    except Exception as exc:
        emit(mode, "error", f"Stage Manager blocked generation: {exc}. Check its dashboard; do not retry an uncertain start.")
        return 1

    recovery = f"Stage Manager job {job_id}: lease not released. Verify the worker stopped and ComfyUI is idle, then recover in Stage Manager."
    notice(mode, f"Stage Manager authorized Understudy job {job_id}.")
    try:
        if cancel is not None and cancel.exists():
            emit(mode, "cancelled", "Cancelled before generation.")
            code = 0
        else:
            code = runner(mode, target, original)
    except BaseException as exc:
        notice(mode, recovery)
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        emit(mode, "error", f"Backstage failed: {exc}. {recovery}")
        return 1
    if code != 0 or (cancel is not None and cancel.exists()):
        notice(mode, recovery)
        return code
    try:
        if not idle_check():
            raise RuntimeError("ComfyUI still has work queued or running.")
    except Exception as exc:
        notice(mode, f"{recovery} ({exc})")
        return code
    try:
        client.finish(job_id)
    except Exception as exc:
        notice(mode, f"{recovery} Finish response uncertain: {exc}")
    else:
        notice(mode, f"Stage Manager released Understudy job {job_id}.")
    return code


def main():
    if len(sys.argv) < 4 or sys.argv[1] not in ("single", "lab") or sys.argv[2] != "--":
        print("This worker must be launched by Understudy-Stage-Manager.", file=sys.stderr)
        return 2
    return managed(sys.argv[1], sys.argv[3:])


if __name__ == "__main__":
    sys.exit(main())
