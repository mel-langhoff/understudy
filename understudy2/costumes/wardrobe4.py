"""Costume Department 4: single-reference, native Director engine orchestration."""
from pathlib import Path
import time, hashlib, json, uuid
from PIL import Image
from .direction import STUDIES, PLATES, FREEDOM, IDENTITY, prepare_source
from .render import label
from .fitting41 import directives, region_composite, box_for
from .babies_academy import lesson, evidence
from .babies_visual import enabled, neutral_identity, role_prompt, style_bytes

MAGE = "Mage-Flow-Edit Turbo"
KLEIN = "Klein 4B FP8"
AUTO = "Alphonse chooses"
COMPARE = "Compare Mage + Klein"
ENGINES = (MAGE, KLEIN, AUTO, COMPARE)

def fingerprint(image):
    image = image.convert("RGB")
    return hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest()

def prompt_for(data, revision=False):
    base, mode = data["base"], data["mode"]
    if type(base) is not int or not 1 <= abs(base) <= 57 or mode not in ("Artistic","Stencil"):
        raise ValueError("Choose a valid style and output mode.")
    notes = data.get("notes","").strip()
    if data.get("custom") and not notes:
        raise ValueError("Enter your custom direction.")
    correction = data.get("correction","").strip()
    if revision and not correction:
        raise ValueError("Describe the revision.")
    medium = label(base).split("  ",1)[1]
    recipe, _, palette = (STUDIES[base-1] if base>0 else PLATES[-base-1]).partition("|")
    parts = [
        "Transform the supplied image into artwork. The source image is the sole authority for its content. Preserve every existing subject, object, species, structure, proportion, visible lettering and spatial arrangement. Change artistic rendering only. Do not anthropomorphize, invent anatomy, introduce new objects or reinterpret existing structures as other subjects."
    ]
    visual=enabled(data,revision)
    if visual:
        parts[0]=parts[0].replace("It is the only visual reference.", "It is the only content reference.")
        parts.append(role_prompt(mode))
    if revision:
        parts += ["This reference is the selected finished take. Preserve all unaffected areas and its visual style.", "Requested revision: "+correction]
    else:
        parts += neutral_identity(data["identity"],data["freedom"],data.get("face_fidelity",False)) if visual else [IDENTITY[data["identity"]], FREEDOM[data["freedom"]]]
    if not data.get("custom") and not revision:
        recipe = lesson(base, medium, mode, recipe)
        parts += [
            "Render the requested area in "+medium+"." if data.get("focus","Whole image")!="Whole image" else "Render the whole subject in "+medium+".", recipe]
        if mode=="Artistic" and palette and data.get("palette","Style default")=="Style default": parts.append("Palette: "+palette)
    if notes and not revision: parts.append("Artist direction: "+notes)
    parts += directives(dict(data,face_fidelity=False) if visual else data)
    if mode=="Stencil":
        parts += ["Create pure black ink on clean white. Use selective solid shadows, clear contours, readable detail, open highlights and clean white gaps. No grayscale washes or gradients."]
    else:
        parts += ["Create finished artwork in the requested medium. Preserve intentional color when the style calls for it."]
        if data.get("focus","Whole image")=="Whole image" and not data.get("region"): parts.append("Do not leave photographic patches.")
    parts += ["No invented text, watermark, panel, or frame."]
    prompt = " ".join(parts)
    if len(prompt)>4000: raise ValueError("Art direction is too long; shorten it to fit the 4000-character prompt.")
    return prompt

def choose(engine, available, preference=None):
    if engine==COMPARE:
        if not all(e in available for e in (MAGE,KLEIN)): raise RuntimeError("Comparison requires both installed workflows.")
        return [MAGE,KLEIN]
    if engine==AUTO:
        for e in (preference,MAGE,KLEIN):
            if e in available: return [e]
        raise RuntimeError("Neither Mage nor Klein is available in ComfyUI.")
    if engine not in (MAGE,KLEIN) or engine not in available:
        raise RuntimeError("Selected workflow is unavailable: "+engine)
    return [engine]

def run(source, reference, data, archive, root, emit, cancel, native_factory=None, local_factory=None, lock_factory=None):
    """Only reference pixels reach Native; source remains the archive's original prepared photo.
    No atlas image, guide image, or previous source is loaded by an engine here.
    """
    from ..director8.native import Native, check
    from ..director8.ensemble import shared_lock
    from ..director8.legacy.local import Local
    root=Path(root)
    source=source.convert("RGB").copy()
    reference=reference.convert("RGB").copy()
    revision=bool(data.get("parent"))
    if not revision and fingerprint(source)!=fingerprint(reference):
        raise ValueError("Fresh generation must use the current prepared photo, not a style reference.")
    prompt=prompt_for(data,revision)
    if data.get("region"):
        if data["mode"]!="Artistic":raise ValueError("Exact region protection is available for Artistic takes. Use Director for binary region refinement.")
        box_for(data["region"],reference.size)
    if type(data["seed"]) is not int or not 0<=data["seed"]<2**63: raise ValueError("Invalid seed.")
    if data["edge"] not in (512,640,768,1024): raise ValueError("Invalid size.")
    folder=root/"output"/"costume4"/uuid.uuid4().hex
    folder.mkdir(parents=True)
    source.save(folder/"source.png"); reference.save(folder/"reference.png")
    manifest={"version":4,"source_sha256":fingerprint(source),"reference_sha256":fingerprint(reference),"reference_role":"selected_take" if revision else "selected_photo","style_reference_count":0,"prompt":prompt,"takes":[],"status":"running"}
    def save_report():
        temp=folder/"report.tmp";temp.write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf8");temp.replace(folder/"report.json")
    manifest["style_education"]=evidence(data["base"], label(data["base"]).split("  ",1)[1], data.get("custom",False), revision)
    save_report()
    records=[]
    visual_ref=None
    try:
        check(cancel)
        if enabled(data,revision):
            emit("Retrieving verified visual style samples",0,0)
            visual_ref,audit=style_bytes(data["base"],label(data["base"]).split("  ",1)[1])
            manifest["visual_style"]=audit
            (folder/"style-swatch.png").write_bytes(visual_ref)
            save_report()
        with (lock_factory or shared_lock)(root):
            emit("Checking available Mage / Klein workflows",0,0)
            native=(native_factory or Native)(root.parent/"ComfyUI_windows_portable/ComfyUI")
            local=(local_factory or Local)()
            available=[e for e in (MAGE,KLEIN) if (native.visual_available(e) if visual_ref is not None else native.available(e))]
            if visual_ref is not None and not available:raise RuntimeError("No installed engine advertises compatible two-reference conditioning. Run visual doctor or turn off visual guidance.")
            chosen=choose(data["engine"],available,data.get("preferred_engine"))
            for index,engine in enumerate(chosen):
                check(cancel);local.require_idle()
                if index: local.free_comfy()
                emit(f"{engine} · take {index+1}/{len(chosen)}",0,0)
                start=time.monotonic()
                def progress(stage,msg,value=0,total=0):
                    emit(f"{index+1}/{len(chosen)} · {msg}",value,total)
                path,meta=native.run(engine,reference,prompt,data["seed"],data["edge"],folder/f"take-{index+1}",cancel,progress,root/"output"/"costume4-cache" if data.get("cache") and visual_ref is None else None, **({"style_reference":visual_ref} if visual_ref is not None else {}))
                check(cancel)
                if visual_ref is not None:manifest["style_reference_count"]=1
                with Image.open(path) as im: raw=im.convert("RGB")
                detail=dict(data, engine=engine, requested_engine=data["engine"], prompt=prompt, guide_name="", operation="Costume 4 native edit", generated_mode=data["mode"], source_sha256=manifest["source_sha256"], reference_sha256=manifest["reference_sha256"], reference_role=manifest["reference_role"], style_reference_count=manifest["style_reference_count"], workflow=meta, seconds=round(time.monotonic()-start,2), run_folder=str(folder))
                if visual_ref is not None:detail["visual_style_evidence"]=manifest["visual_style"]
                if data["mode"]=="Stencil":
                    from .takes import finish
                    proof=finish(raw,data["threshold"])
                    ink=proof.convert("L").histogram()[0]/(proof.width*proof.height)
                    detail["ink_fraction"]=ink
                    detail["technical_warning"]="Check missing detail or heavy shadows." if not .01<=ink<=.65 else ""
                if data.get("region"):
                    raw=region_composite(reference,raw,data["region"])
                    detail["operation"]="Fitting Room protected region composite"
                    detail["native_raw"]=str(path)
                record=archive.add(source,raw,None,detail)
                records.append(record)
                manifest["takes"].append({"id":record[1]["id"],"engine":engine,"archive":str(record[0])})
                save_report()
                emit(f"Saved {engine} take",1,1)
        manifest["status"]="complete"
    except Exception as exc:
        from ..director8.native import Cancelled
        manifest["status"]="cancelled" if isinstance(exc,Cancelled) else "failed"
        manifest["error"]=str(exc)
    finally: save_report()
    return records,manifest
