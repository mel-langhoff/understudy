# Understudy — Stage Manager integration

Optional additive integration for Stage Manager 1.0. Nothing is installed into
Backstage, ComfyUI, Director, or Understudy's original Python modules.

## Windows (Git Bash)

Extract this ZIP into the existing Understudy repo (do not replace your repo).
Keep the files beside the understudy2 folder:
```bash
cd ~/Documents/coding_projects/understudy
unzip -n ~/Downloads/Understudy-Stage-Manager.zip
./Understudy-Stage-Manager.bat
```

Before generating: launch Stage Manager 1.0, select Inference, and start your
existing ComfyUI server. Do not run a training job or another unmanaged inference
job simultaneously. This optional launcher deliberately does not auto-start
ComfyUI or bypass resource admission. If ComfyUI is offline, start it with your
normal portable launcher and retry only after confirming Stage Manager is idle.
The ordinary Understudy launcher is untouched.

The managed launcher intercepts the two archived QProcess generation entry
points: the single-image Backstage worker and the Stencil Lab studio module.
They run in Backstage's existing Python environment and preserve the same
generation options, progress, image files and LoRA selection. No visual-quality
change is intended. The existing GPU admission and model-unloading policy
belongs to Stage Manager.

Successful generation releases its lease only after checking the ComfyUI queue.
Failures and cancellations may leave a lease intentionally active, since a
remote inference job might still be running. The dashboard and
understudy-stage-manager.log record job information. Confirm the worker and
external jobs have stopped before using Stage Manager's explicit recovery.
Do not manually recover an active job merely to get around resource admission.
A finish-response timeout is not retried automatically. Check dashboard state.
If authorization fails, ensure the old API server is stopped and Stage Manager
1.0 is running with its persisted credentials; never paste authentication tokens.

The gate is cooperative, not an OS-wide GPU lock. Other launchers and any
additional generation paths not using these two archived modules are not managed.
The supplied source archive (December 22) was inspected, but the newest live
Windows checkout, actual models, local GPU and live server handoff were not
available for testing. The original launcher remains a fallback. Do not
launch both versions for simultaneous generation.

## Tests

```bash
cd ~/Documents/coding_projects/understudy
./.venv/Scripts/python.exe -m pytest tests/test_understudy_stage_manager.py -q
```

Unit tests use local fakes, no model downloads or GPU. Removal: delete only the
four added root files and the added test file (plus optional runtime log).
