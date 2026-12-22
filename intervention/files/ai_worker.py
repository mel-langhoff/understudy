"""Understudy's local, single-photo adapter around Backstage's existing FLUX builder."""

import argparse
import copy
import hashlib
import json
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageOps

ROOT = Path.cwd().resolve()
sys.path.insert(0, str(ROOT))
COMFY = ROOT.parent / "ComfyUI_windows_portable" / "ComfyUI"
PREFIX = "UNDERSTUDY\t"


def emit(event, **fields):
    print(
        PREFIX + json.dumps({"event": event, **fields}, ensure_ascii=True), flush=True
    )


def stage_image(source, dest, reference=False):
    with Image.open(source) as raw:
        rgba = ImageOps.exif_transpose(raw).convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert(
            "RGB"
        )
        im.save(dest, "PNG")


def build_prompt(workflow, photo, references, instructions, prefix):
    """Use the verified node IDs from flux_audition.py and art_batch_paired.py."""
    w = copy.deepcopy(workflow)
    for id_, expected in {
        "54": "LoadImage",
        "17": "ReferenceMultiLatent",
        "4": "CLIPTextEncode",
        "9": "SaveImage",
    }.items():
        if id_ not in w or w[id_].get("class_type") != expected:
            raise ValueError(
                f"Backstage workflow has changed: expected {expected} at node {id_}."
            )
    if (
        "7" not in w
        or w["7"].get("class_type") != "KSampler"
        or "steps" not in w["7"]["inputs"]
    ):
        raise ValueError("Backstage sampler node 7 is missing.")
    ref_inputs = w["17"]["inputs"]
    sampler = w["7"]["inputs"]
    # Validate the real conditioning route rather than assuming node 54 is used.
    for field, expected in (
        ("positive", ["17", 0]),
        ("negative", ["17", 1]),
        ("latent_image", ["17", 2]),
    ):
        if sampler.get(field) != expected:
            raise ValueError(
                f"Backstage sampler {field} no longer uses ReferenceMultiLatent."
            )
    if ref_inputs.get("positive") != ["4", 0]:
        raise ValueError(
            "Backstage reference conditioner no longer uses the selected prompt."
        )
    if w["9"]["inputs"].get("images") != ["8", 0] or w.get("8", {}).get(
        "inputs", {}
    ).get("samples") != ["7", 0]:
        raise ValueError(
            "Backstage save node no longer receives this sampler's artwork."
        )
    keys = [
        k
        for k, v in ref_inputs.items()
        if k.startswith("images.image") and v == ["54", 0]
    ]
    if len(keys) != 1:
        raise ValueError(
            "Expected one reference-image connection from the source photo at node 54."
        )
    photo_key = keys[0]
    try:
        first_index = int(photo_key.removeprefix("images.image"))
    except ValueError:
        raise ValueError("Unexpected source reference port.") from None
    stale = []
    for key in list(ref_inputs):
        if key.startswith("images.image") and key != photo_key:
            link = ref_inputs.pop(key)
            if isinstance(link, list) and len(link) == 2:
                stale.append(str(link[0]))
    # Remove a detached reference loader only when other nodes no longer use it.
    for node in stale:
        if node != "54" and w.get(node, {}).get("class_type") == "LoadImage":
            used = any(
                isinstance(value, list) and len(value) == 2 and value[0] == node
                for item in w.values()
                for value in item.get("inputs", {}).values()
            )
            if not used:
                del w[node]
    w["54"]["inputs"]["image"] = photo
    for i, path in enumerate(references, first_index + 1):
        node = str(max(map(int, w)) + 1)
        w[node] = {"class_type": "LoadImage", "inputs": {"image": path}}
        ref_inputs[f"images.image{i}"] = [node, 0]
    if not instructions.strip():
        raise ValueError("An art direction is required")
    w["4"]["inputs"]["text"] = instructions
    w["9"]["inputs"]["filename_prefix"] = prefix
    return w


def local_url(value):
    url = urlsplit(value)
    if (
        url.scheme != "http"
        or url.hostname not in {"127.0.0.1", "localhost", "::1"}
        or url.username
        or url.password
    ):
        raise ValueError("Only the local ComfyUI HTTP server is supported.")
    return value.rstrip("/")


def select_references(request, source):
    selected = [Path(p) for p in request.get("references", [])]
    role = request.get("guide_role", "none")
    if role not in {"none", "text_style", "full_style", "draft", "refinement"}:
        raise ValueError("Unknown image reference role.")
    expected = int(role in {"full_style", "draft", "refinement"})
    if len(selected) != expected:
        raise ValueError(
            "Image references do not match the selected reference role. Description-only generation accepts zero image guides."
        )
    if request.get("stage") == "draft" and (selected or role != "none"):
        raise ValueError("The preliminary drawing must use only the source photograph.")
    for p in selected:
        if not p.is_file() or p.resolve() == source.resolve():
            raise ValueError("Invalid guide file.")
    return selected


def output_image(result, base):
    if result.get("status", {}).get("status_str") != "success":
        raise RuntimeError(
            "ComfyUI generation failed: " + str(result.get("status", {}))[:1400]
        )
    for image in result.get("outputs", {}).get("9", {}).get("images", []):
        if image.get("type") != "output":
            continue
        path = (base / image.get("subfolder", "") / image["filename"]).resolve()
        if not path.is_relative_to(base.resolve()):
            raise RuntimeError("Unexpected output path.")
        if path.is_file():
            return path
    raise RuntimeError(
        "Generation completed but no saved stencil was returned by node 9."
    )


def sampling_event(raw, job):
    if not isinstance(raw, str):
        return None
    try:
        message = json.loads(raw)
        data = message.get("data", {})
        if (
            message.get("type") == "progress"
            and data.get("prompt_id") == job
            and str(data.get("node", "7")) == "7"
        ):
            step, total = int(data["value"]), int(data["max"])
            if total > 0 and 0 <= step <= total:
                return step, total
    except (ValueError, TypeError, KeyError, AttributeError):
        pass
    return None


def apply_adapter(workflow, name, strength, available):
    if (
        not name
        or name not in available
        or not name.lower().endswith(".safetensors")
        or not isinstance(strength, (int, float))
        or not 0 < strength <= 1
    ):
        raise ValueError(
            "Use an installed, compatible local .safetensors LoRA and strength from 1 to 100 percent."
        )
    result = copy.deepcopy(workflow)
    sampler = result["7"]["inputs"]
    node = str(max(map(int, result)) + 1)
    result[node] = dict(
        class_type="LoraLoaderModelOnly",
        inputs=dict(model=sampler["model"], lora_name=name, strength_model=strength),
    )
    sampler["model"] = [node, 0]
    return result


def run(request_path):
    # Imports use Backstage's existing venv. No internet or model downloads.
    import requests
    from flux_audition import build_workflow, BASE_URL

    request_path = Path(request_path).resolve()
    workdir = request_path.parent
    request = json.loads(request_path.read_text(encoding="utf-8"))
    cancel = workdir / "cancel"
    source = workdir / "source.png"
    if not COMFY.is_dir():
        raise RuntimeError(f"ComfyUI folder not found: {COMFY}")
    base = local_url(BASE_URL)
    session = requests.Session()
    session.trust_env = False
    ws = None
    job = None
    staged = None
    complete = False
    submitted = False
    try:
        emit("status", message="Checking local ComfyUI server…")
        try:
            session.get(
                base + "/system_stats", timeout=5, allow_redirects=False
            ).raise_for_status()
        except requests.RequestException as exc:
            raise RuntimeError(
                "Start ComfyUI with comfy in a second Git Bash window. Wait until "
                + base
                + " is ready, then retry."
            ) from exc
        refs = select_references(request, source)
        role = request.get("guide_role", "none")
        emit(
            "references",
            names=[
                (
                    "Same-subject draft"
                    if role == "draft"
                    else (
                        "Prior take" if role == "refinement" else "External image guide"
                    )
                )
                for p in refs
            ],
        )
        if cancel.exists():
            emit("cancelled", message="Cancelled before submitting.")
            return
        run_id = uuid.uuid4().hex
        staged = COMFY / "input" / "understudy" / run_id
        staged.mkdir(parents=True)
        stage_image(source, staged / "source.png")
        files = []
        for i, path in enumerate(refs, 1):
            name = f"reference_{i}.png"
            stage_image(path, staged / name, True)
            files.append(f"understudy/{run_id}/{name}")
        workflow = build_prompt(
            build_workflow(),
            f"understudy/{run_id}/source.png",
            files,
            request["guided_text"],
            f"understudy/{run_id}/costume",
        )
        if cancel.exists():
            emit("cancelled", message="Cancelled before submitting.")
            return

        if request.get("adapter"):
            info = session.get(
                base + "/object_info/LoraLoaderModelOnly",
                timeout=10,
                allow_redirects=False,
            )
            info.raise_for_status()
            names = info.json()["LoraLoaderModelOnly"]["input"]["required"]["lora_name"]
            choices = (
                names[0] if isinstance(names[0], list) else names[1].get("options", [])
            )
            workflow = apply_adapter(
                workflow, request["adapter"], request["strength"], choices
            )
        sampler = workflow["7"]["inputs"]
        seed_key = next(
            (k for k in ("seed", "noise_seed") if type(sampler.get(k)) is int), None
        )
        if seed_key and type(request.get("fixed_seed")) is int:
            sampler[seed_key] = request["fixed_seed"]
        if seed_key is None:
            raise ValueError("Cannot assign a repeatable seed to sampler node 7.")
        (workdir / "settings.json").write_text(
            json.dumps(
                {
                    "sampler": sampler,
                    "stage": request.get("stage", "final"),
                    "guide_role": role,
                    "input_images": [
                        {
                            "role": "source" if i == 0 else role,
                            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                            "file": path.name,
                        }
                        for i, path in enumerate(
                            [staged / "source.png"]
                            + [COMFY / "input" / f for f in files]
                        )
                    ],
                    "megapixels": workflow["17"]["inputs"].get("resolution.megapixels"),
                    "models": {
                        node: {
                            k: v
                            for k, v in item["inputs"].items()
                            if k.endswith("_name")
                        }
                        for node, item in workflow.items()
                        if any(k.endswith("_name") for k in item["inputs"])
                    },
                }
            ),
            encoding="utf8",
        )
        emit(
            "recipe", paths=[str(p.resolve()) for p in refs], seed=sampler.get(seed_key)
        )
        client_id = str(uuid.uuid4())
        try:
            import websocket

            ws = websocket.create_connection(
                base.replace("http://", "ws://", 1) + "/ws?clientId=" + client_id,
                timeout=5,
            )
            ws.settimeout(1)
        except Exception:
            emit(
                "status",
                message="Live sampling updates unavailable; checking completion via history.",
            )
            if ws:
                ws.close()
            ws = None
        emit("status", message="Submitting one photograph to Backstage…")
        submitted = True
        response = session.post(
            base + "/prompt",
            json={"prompt": workflow, "client_id": client_id},
            timeout=30,
            allow_redirects=False,
        )
        if not response.ok or response.is_redirect:
            raise RuntimeError("ComfyUI rejected the workflow: " + response.text[:1600])
        job = response.json()["prompt_id"]
        emit("status", message="Queued / loading model…")
        last_poll = 0
        started = time.monotonic()
        while True:
            if cancel.exists():
                # Delete only this job if still pending. Never interrupt another client's GPU work.
                try:
                    session.post(
                        base + "/queue",
                        json={"delete": [job]},
                        timeout=5,
                        allow_redirects=False,
                    ).raise_for_status()
                except requests.RequestException:
                    pass
                emit(
                    "cancelled",
                    message="Stopped waiting. If already running, ComfyUI may finish this job in its output folder.",
                )
                return
            if time.monotonic() - started > 3600:
                raise TimeoutError(
                    "Stopped waiting after one hour. Check ComfyUI history."
                )
            if ws is not None:
                try:
                    progress = sampling_event(ws.recv(), job)
                    if progress:
                        emit("progress", step=progress[0], total=progress[1])
                except websocket.WebSocketTimeoutException:
                    pass
                except (OSError, websocket.WebSocketException):
                    ws.close()
                    ws = None
                    emit(
                        "status",
                        message="Live progress disconnected. Waiting for actual completion.",
                    )
            else:
                time.sleep(0.5)
            now = time.monotonic()
            if now - last_poll < 1.5:
                continue
            last_poll = now
            response = session.get(
                base + "/history/" + job, timeout=10, allow_redirects=False
            )
            response.raise_for_status()
            result = response.json().get(job)
            if not result:
                continue
            complete = True
            emit("status", message="Loading AI artwork…")
            saved = output_image(result, COMFY / "output")
            dest = workdir / "result.png"
            stage_image(saved, dest)
            gallery = ROOT / "output"
            gallery.mkdir(exist_ok=True)
            stage_image(saved, gallery / f"understudy_{run_id}.png")
            (gallery / f"understudy_{run_id}.json").write_text(
                json.dumps(
                    {
                        "prompt": request["guided_text"],
                        "seed": sampler.get(seed_key),
                        "style": request.get("style"),
                        "mode": request.get("mode"),
                        "reference": [p.name for p in refs],
                        "guide_role": role,
                        "stage": request.get("stage", "final"),
                        "workflow": json.loads(
                            (workdir / "settings.json").read_text("utf8")
                        ),
                    },
                    indent=2,
                ),
                encoding="utf8",
            )
            emit(
                "result",
                path=str(dest),
                gallery=str(gallery / f"understudy_{run_id}.png"),
            )
            return
    finally:
        if ws:
            ws.close()
        session.close()
        # A submitted, unfinished prompt may still need its input files.
        if staged and (complete or not submitted):
            import shutil

            shutil.rmtree(staged, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    args = parser.parse_args()
    try:
        run(args.request)
    except Exception as error:
        emit("error", message=f"{type(error).__name__}: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
