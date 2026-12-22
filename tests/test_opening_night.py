from pathlib import Path
import sys
import json
import pytest
from PIL import Image, ImageChops
from understudy2.core import Project
from understudy2.opening_night.finishing import Edit, LayerStack
from understudy2.opening_night import sessions, review, production, models
from understudy2.opening_night.queue import Queue

def test_local_layer_roundtrip(tmp_path):
    base=Image.new("RGB",(50,40),"white")
    st=LayerStack(base)
    st.append(Edit("mask",(5,5,40,30),"Fill black"))
    st.append(Edit("erase",(10,10,20,20),"Erase to white"))
    assert st.render().getpixel((15,15))==(255,255,255)
    assert st.render().getpixel((6,6))==(0,0,0)
    assert st.render().getpixel((0,0))==(255,255,255)
    st.toggle(1);assert st.render().getpixel((15,15))==(0,0,0)
    st.undo();assert st.render().getpixel((15,15))==(255,255,255)
    st.redo();assert st.render().getpixel((15,15))==(0,0,0)
    st.undo();st.move(1,-1); assert st.render().getpixel((15,15))==(0,0,0)
    st.append(Edit("redraw",(2,2,6,6),"AI replacement",patch=Image.new("RGB",(2,2),"red")))
    p=tmp_path/"test.finish";sessions.save(st,p)
    new=sessions.load(p)
    assert ImageChops.difference(st.render(),new.render()).getbbox() is None
    assert base.getpixel((6,6))==(255,255,255)
    with pytest.raises(ValueError):st.append(Edit("bad",(-1,0,2,2),"Fill black"))

def test_project_saved_edit_history(tmp_path):
    p=Project();p.change(Image.new("RGB",(4,4),"white"));p.change(Image.new("RGB",(4,4),"black"));p.undo()
    path=tmp_path/"project.understudy";p.save(path)
    q=Project.read(path);q.redo();assert q.stencil.getpixel((0,0))==(0,0,0)
    q.undo();q.undo();assert q.stencil is None

def test_queue_snapshots_and_recovery(tmp_path):
    queue=Queue(tmp_path/"queue")
    image=Image.new("RGB",(5,5),"red")
    guide=tmp_path/"ref.png";image.save(guide)
    r=queue.add(image,"Example",{"references":[str(guide)],"mode":"none","fixed_seed":7})
    folder=queue.directory(r["id"]);guide.unlink()
    assert Path(r["request"]["references"][0]).is_file()
    image.paste("blue",(0,0,5,5))
    assert Image.open(folder/"source.png").getpixel((0,0))==(255,0,0)
    queue.save(r["id"],status="running",prompt_id="existing")
    queue.recover();assert queue.get(r["id"])["status"]=="interrupted"
    assert queue.get(r["id"])["prompt_id"]=="existing"
    queue.retry(r["id"]);queue.cancel(r["id"])
    assert queue.get(r["id"])["status"]=="cancelled"
    with pytest.raises(ValueError):queue.directory("../danger")

def test_technical_checks():
    white=Image.new("RGB",(20,20),"white")
    assert review.evaluate(white)["verdict"]=="Not ready for the stage."
    white.paste("black",(0,0,10,20))
    assert review.evaluate(white)["score"]==100
    assert review.evaluate(white,white)["source_difference"]==0
    assert review.evaluate(white,white)["verdict"]=="An artistic choice, apparently."

def test_tiled_print_and_pdf(tmp_path):
    im=Image.new("RGB",(120,80),"black")
    pages=list(production.sheets(im,12,8,dpi=150))
    assert len(pages)==2 and all(p.size==(1275,1650) for p in pages)
    out=tmp_path/"tiles.pdf"; count=production.export(im,out,12,8,dpi=150)
    assert count==2 and out.read_bytes().startswith(b"%PDF")

def test_local_lora_graph(tmp_path):
    comfy=tmp_path/"ComfyUI"; (comfy/"models/diffusion_models").mkdir(parents=True)
    (comfy/"models/loras").mkdir()
    checkpoint="flux3-image-klein-test.safetensors";adapter="rehearsal.safetensors"
    (comfy/"models/diffusion_models"/checkpoint).touch()
    (comfy/"models/loras"/adapter).touch()
    selected=models.validate(dict(checkpoint=checkpoint,lora=adapter,strength=.7),comfy)
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"backstage"))
    from understudy_model_options import apply
    w={"59":{"class_type":"UNETLoader","inputs":{"unet_name":"previous"}},
       "7":{"class_type":"KSampler","inputs":{"model":["59",0]}},
       "17":{"class_type":"ReferenceMultiLatent","inputs":{}}}
    apply(w,selected,comfy)
    connection=w["7"]["inputs"]["model"]
    assert w[connection[0]]["class_type"]=="LoraLoaderModelOnly"
    assert w["59"]["inputs"]["unet_name"]==checkpoint
    with pytest.raises(ValueError):models.validate(dict(lora="../oops"),comfy)

def test_both_themes_and_finishing_dialog(tmp_path,monkeypatch):
    from PySide6.QtWidgets import QApplication
    from understudy2.app import Window
    from understudy2.themes.appearance import apply_theme
    from understudy2.opening_night.ui import FinishDialog, QueueDialog
    monkeypatch.setenv("UNDERSTUDY_DATA_DIR",str(tmp_path))
    app=QApplication.instance() or QApplication([])
    for theme in ("art_deco","george_foreman"):
        apply_theme(app,theme)
        w=Window(demo=False);s=w.current()
        s.project.change(Image.new("RGB",(40,40),"white"));s.sync()
        menus=[a.text() for a in w.menuBar().actions()]
        assert "Opening Night" in menus and "Fourth Wall" in menus
        dlg=FinishDialog(s);dlg.op.setCurrentText("Fill black");dlg.add()
        assert dlg.stack.render().getpixel((0,0))==(0,0,0)
        dlg.commit();assert s.project.stencil.getpixel((0,0))==(0,0,0)
        q=QueueDialog(w);assert q.list.count()==0
        q.deleteLater();dlg.deleteLater();w.deleteLater()
    apply_theme(app,"art_deco")

def test_recover_without_gpu(tmp_path):
    from understudy2.opening_night.queue import recover_result
    q=Queue(tmp_path/"queue")
    rec=q.add(Image.new("RGB",(10,10),"white"),"take",{})
    job=rec["id"];q.save(job,status="interrupted",prompt_id="abc",base_url="http://127.0.0.1:8188")
    comfy=tmp_path/"comfy";(comfy/"output").mkdir(parents=True)
    Image.new("RGB",(10,10),"black").save(comfy/"output"/"stencil.png")
    def fetch(url):
        assert url=="http://127.0.0.1:8188/history/abc"
        return {"abc":{"status":{"status_str":"success"},"outputs":{"9":{"images":[{"type":"output","filename":"stencil.png"}]}}}}
    assert recover_result(q,job,comfy,fetch)["status"]=="complete"
    assert (q.directory(job)/"result.png").is_file()

def test_training_preflight(tmp_path):
    import struct,importlib.util
    spec=importlib.util.spec_from_file_location("preflight",Path(__file__).resolve().parents[2]/"rehearsal/rehearsal41/preflight.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    assert not mod.inspect_model(tmp_path)["ok"]
    (tmp_path/"modular_model_index.json").write_text("{}")
    for sub in ("transformer","text_encoder","vae"):
        folder=tmp_path/sub;folder.mkdir();(folder/"config.json").write_text("{}")
        header=json.dumps({"x":{"dtype":"U8","shape":[2],"data_offsets":[0,2]}}).encode()
        (folder/"weights.safetensors").write_bytes(struct.pack("<Q",len(header))+header+b"ab")
    (tmp_path/"text_encoder/tokenizer.json").write_text("{}")
    assert mod.inspect_model(tmp_path)["ok"]
    (tmp_path/"vae/weights.safetensors").write_bytes(b"truncated")
    assert not mod.inspect_model(tmp_path)["ok"]

def test_adapter_import_does_not_overwrite(tmp_path):
    import struct
    source=tmp_path/"trained.safetensors"
    header=json.dumps({"transformer.lora_A.weight":{"dtype":"U8","shape":[2],"data_offsets":[0,2]}}).encode()
    source.write_bytes(struct.pack("<Q",len(header))+header+b"ab")
    comfy=tmp_path/"comfy"
    assert models.import_adapter(source,comfy)==source.name
    assert (comfy/"models/loras"/source.name).read_bytes()==source.read_bytes()
    with pytest.raises(FileExistsError):models.import_adapter(source,comfy)
