"""Read current controls and execute only a single explicitly approved action."""
from pathlib import Path
import json,sqlite3
from . import brain

BACKSTAGE=Path(__file__).resolve().parents[3]/"backstage"
def choices(values):return {"type":"choices","choices":list(dict.fromkeys(values))}
def text(limit):return {"type":"text","limit":limit}
def number(w,integer=False):return {"type":"number","min":w.minimum(),"max":w.maximum(),"integer":integer}
def labels(w):return [w.itemText(i) for i in range(w.count()) if w.itemText(i)]
def select(w,value):
    i=w.findText(value)
    if i<0:raise ValueError("That option is no longer available.")
    w.setCurrentIndex(i)
def academy_rules(root=BACKSTAGE):
    p=Path(root)/"output/director-academy/academy.sqlite3"
    if not p.is_file():return []
    try:
        with sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=1) as d:
            rows=d.execute("SELECT body FROM rules WHERE enabled=1 ORDER BY origin='built-in curriculum', id LIMIT 4").fetchall()
            return [brain.bounded_text(r[0],200) for r in rows]
    except sqlite3.Error:return []
def snapshot(context,scope,images,state):
    return {"context":context,"scope":scope,"images":images,
            "token":(scope,tuple((k,brain.fingerprint(im)) for k,im in images),json.dumps(context,sort_keys=True),state)}
def source_scope(studio,photo):
    return (id(studio),id(studio.project),brain.fingerprint(photo))
def studio_snapshot(panel):
    w=panel.window;s=w.current() if w.stack.currentIndex()==0 else None
    actions={"remember_rule":text(500)}
    ctx={"workspace":"Studio / Director","actions":actions}
    if s is None or not hasattr(s,"project"):return snapshot(ctx,("no project",),[],None)
    from ..icon_live.core import prepared_photo
    p=s.project;photo=prepared_photo(s);stencil=getattr(p,"stencil",None)
    ctx.update({"source_size":list(photo.size) if photo is not None else None,
                "stencil_size":list(stencil.size) if stencil is not None else None,
                "precut_source":getattr(p,"isolated_photo",None) is not None})
    if photo is not None:
        actions.update({"open_tool":choices(["Icon Gold","Edge finder","Director workshop"]),"append_direction":text(800)})
    im=[(n,i) for n,i in (("source photo",photo),("current stencil",stencil)) if i is not None]
    return snapshot(ctx,source_scope(s,photo),im,brain.bounded_text(getattr(s,"_atelier_note",""),1000))
def studio_execute(panel,a):
    k,v=a["kind"],a["value"]
    if k=="remember_rule":brain.remember(v);return "Saved artistic preference."
    s=panel.window.current()
    if k=="append_direction":
        s._atelier_note=v
        panel.message_submitted.emit(v)
        return "Direction staged for this project. Review it before generating."
    if k=="open_tool":
        if v=="Icon Gold":
            from ..icon_live import show
            show(s)
        elif v=="Edge finder":
            from ..icon_live.gold.studio26 import edit
            edit(s)
        elif v=="Director workshop":
            from ..director8.ui import launch_for_studio
            launch_for_studio(s,fresh=False)
        else:raise ValueError("Unknown tool.")
        return "Opened "+v+"."
    raise ValueError("Unknown action.")

NUMBERS={"set_threshold":"threshold","set_denoise":"denoise","set_strength":"strength","set_cfg":"cfg","set_steps":"steps"}
COMBOS={"set_subject":"subject18","set_reference":"guide18","set_crop":"crop24","set_edge":"edge","set_ink_finish":"ink_mode"}
TOOLS={"Reference gallery":"gallery","Fidelity directions":"fidelity","Inspect background":"inspect_background","The Critic":"critic","Local ink adjustment":"local_ink","Compare saved takes":"compare","Load recipe":"recipe_list"}
def gold_snapshot(h):
    if h.work is not None:raise ValueError("A stencil job is running. Wait until it finishes.")
    ctx={"workspace":"Icon Gold 27","settings":{},"actions":{"remember_rule":text(500)}}
    settings=ctx["settings"];actions=ctx["actions"]
    for k,n in NUMBERS.items():
        w=getattr(h,n)
        settings[n]=w.value()
        if w.isEnabled():actions[k]=number(w,n in ("steps","threshold"))
    for k,n in COMBOS.items():
        w=getattr(h,n);settings[n]=w.currentText()
        allowed=labels(w)
        if k=="set_crop":allowed=[v for v in allowed if "manual" not in v.lower()]
        if w.isEnabled() and allowed:actions[k]=choices(allowed)
    for n in ("isolate","frame","lock_faces","auto_detail","binary","bypass"):
        if hasattr(h,n):settings[n]=getattr(h,n).isChecked()
    settings["seed"]=h.seed.value()
    for n in ("face_detail23","mouth202"):
        if hasattr(h,n):
            w=getattr(h,n);settings[n]=w.value() if hasattr(w,"value") else w.currentText()
    settings["directions"]=brain.bounded_text(h.scene_note.text(),500)
    try:
        s=h.current_settings24()
        settings["manual_mask"]=bool(s.manual_mask_sha)
        settings["crop_box"]=s.crop_box
        settings["manual_mask_signature"]=s.manual_mask_sha
    except Exception:settings["manual_mask"]="unavailable"
    tools=["Preview / manual crop","Edge finder","Compare saved takes","Load recipe"]
    group=h.subject18.currentData()
    if group and group!="Photo only":tools+=["Reference gallery","Fidelity directions"]
    if group and h.scene_note.isEnabled():actions["append_direction"]=text(800)
    if h.raw is not None:
        tools+=["The Critic"]
        if h.record and not h.bypass.isChecked():tools+=["Local ink adjustment"]
    if settings["manual_mask"] is True or getattr(h,"crop_cache24",None) is not None:tools+=["Inspect background"]
    actions["open_tool"]=choices(tools)
    record=h.record or {};ctx["last_take"]={k:brain.bounded_text(record[k],120) for k in ("version","status","art_pipeline","ink_finish") if k in record}
    for k in ("framing","foreground"):
        d=record.get(k)
        if isinstance(d,dict):ctx["last_take"][k]={name:brain.bounded_text(d.get(name),120) for name in ("status","reason") if name in d}
    ctx["source_size"]=list(h.source.size)
    images=[("source photo",h.source)]
    if h.raw is not None:
        # The same candidate method used by existing preview/export preserves current ink finish and face layers.
        images.append(("current stencil candidate",h.candidate()))
    return snapshot(ctx,(id(h),brain.fingerprint(h.source)),images,
                    (brain.fingerprint(h.raw),h.scene_note.text(),str(record.get("folder",""))))
def gold_execute(h,a):
    from ..icon_live.gold import ui27
    k,v=a["kind"],a["value"]
    if k=="remember_rule":brain.remember(v);return "Saved artistic preference."
    if k in NUMBERS:
        w=getattr(h,NUMBERS[k]);w.setValue(int(v) if k in ("set_steps","set_threshold") else float(v))
    elif k in COMBOS:select(getattr(h,COMBOS[k]),v)
    elif k=="append_direction":ui27.note(h,v)
    elif k=="open_tool":
        if v=="Preview / manual crop":h.crop_button24.click()
        elif v=="Edge finder":h.mask_btn25.click()
        elif v in TOOLS:getattr(ui27,TOOLS[v])(h)
        else:raise ValueError("Unknown tool.")
        return "Opened "+v+"."
    else:raise ValueError("Unknown action.")
    return "Updated "+k.removeprefix("set_").replace("_"," ")+". Review settings; no generation started."
