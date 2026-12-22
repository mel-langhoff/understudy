"""Offline tests. No actual ComfyUI, network, or GPU needed."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import importlib.util
import json
import sys
from pathlib import Path
from PIL import Image
import pytest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton
from understudy2.app import Window
from understudy2.backstage_bridge import GenerationDialog, backstage_paths
from understudy2.themes.appearance import apply_theme

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])

@pytest.fixture
def adapter():
    path = Path(__file__).resolve().parents[2] / "backstage" / "understudy_generate.py"
    spec = importlib.util.spec_from_file_location("understudy_generate_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def workflow():
    return {"54":{"class_type":"LoadImage","inputs":{"image":"old.png"}},
            "17":{"class_type":"ReferenceMultiLatent","inputs":{"images.image0":["54",0],"images.image1":["55",0]}},
            "4":{"class_type":"CLIPTextEncode","inputs":{"text":"old"}},
            "7":{"class_type":"KSampler","inputs":{"steps":20}},
            "9":{"class_type":"SaveImage","inputs":{"filename_prefix":"old"}},
            "55":{"class_type":"LoadImage","inputs":{"image":"oldref.png"}}}

def test_workflow_keeps_source_and_adds_only_new_reference(adapter):
    original = workflow()
    out = adapter.build_prompt(original, "new.png", ["style.png"], "Keep the jawline.", "unique")
    assert original["54"]["inputs"]["image"] == "old.png"
    assert out["54"]["inputs"]["image"] == "new.png"
    assert out["17"]["inputs"]["images.image0"] == ["54", 0]
    ref = out["17"]["inputs"]["images.image1"][0]
    assert out[ref]["inputs"]["image"] == "style.png"
    assert "Keep the jawline." in out["4"]["inputs"]["text"]
    assert out["9"]["inputs"]["filename_prefix"] == "unique"
    assert out["7"]["inputs"]["steps"] == 20

def test_unexpected_reference_wiring_rejected(adapter):
    w = workflow()
    del w["17"]["inputs"]["images.image0"]
    with pytest.raises(ValueError):
        adapter.build_prompt(w, "x", [], "", "id")

def test_progress_is_job_and_sampler_specific(adapter):
    def message(job, node):
        return json.dumps({"type":"progress", "data":{"prompt_id":job,"node":node,"value":3,"max":20}})
    assert adapter.sampling_event(message("mine","7"),"mine") == (3,20)
    assert adapter.sampling_event(message("other","7"),"mine") is None
    assert adapter.sampling_event(message("mine","4"),"mine") is None

def test_outputs_from_correct_node_only(adapter,tmp_path):
    path=tmp_path/"stencil.png"
    Image.new("RGB",(4,4),"black").save(path)
    output={"status":{"status_str":"success"},"outputs":{"9":{"images":[{"type":"output","filename":"stencil.png"}]}}}
    assert adapter.output_image(output,tmp_path)==path
    output["status"]["status_str"]="error"
    with pytest.raises(RuntimeError):
        adapter.output_image(output,tmp_path)

def test_local_only(adapter):
    assert adapter.local_url("http://127.0.0.1:8188/") == "http://127.0.0.1:8188"
    with pytest.raises(ValueError):
        adapter.local_url("https://example.com")

def test_buttons_in_both_themes(app):
    for theme, title in [("art_deco","Generate stencil"),("george_foreman","GENERATE")]:
        apply_theme(app,theme)
        w=Window(demo=False)
        buttons=w.current().findChildren(QPushButton)
        assert any(b.text()==title and b.isEnabled() for b in buttons)
        w.deleteLater()
    apply_theme(app,"art_deco")

@pytest.mark.parametrize("success",[True,False])
def test_actual_qprocess_dialog(app,tmp_path,monkeypatch,success):
    from understudy2 import backstage_bridge
    fake=tmp_path/"understudy_generate.py"
    fake.write_text("""import sys,json
from pathlib import Path
from PIL import Image
root=Path(sys.argv[-1]).parent
print('UNDERSTUDY\\t'+json.dumps({'event':'progress','step':2,'total':4}),flush=True)
if %r:
    Image.new('RGB',(8,8),'black').save(root/'result.png')
    print('UNDERSTUDY\\t'+json.dumps({'event':'result'}),flush=True)
else:
    print('UNDERSTUDY\\t'+json.dumps({'event':'error','message':'Mock failure'}),flush=True)
    sys.exit(1)
""" % success,encoding="utf-8")
    monkeypatch.setattr(backstage_bridge,"backstage_paths",lambda root:(Path(sys.executable),fake))
    for theme in ["art_deco","george_foreman"]:
        apply_theme(app,theme)
        dialog=GenerationDialog(None,Image.new("RGB",(6,6),"white"),{},root=tmp_path)
        result=dialog.exec()
        if success:
            assert result==QDialog.DialogCode.Accepted
            assert dialog.result_image.getpixel((0,0))==(0,0,0)
        else:
            assert result==QDialog.DialogCode.Rejected
            assert dialog.failure=="Mock failure"
            assert dialog.result_image is None
        assert not dialog.workdir.exists()
    apply_theme(app,"art_deco")

def test_cancel_qprocess_does_not_import_result(app,tmp_path,monkeypatch):
    from PySide6.QtCore import QTimer
    from understudy2 import backstage_bridge
    fake=tmp_path/"understudy_generate.py"
    fake.write_text("""import sys,json,time
from pathlib import Path
root=Path(sys.argv[-1]).parent
while not (root/'cancel').exists():time.sleep(.05)
print('UNDERSTUDY\\t'+json.dumps({'event':'cancelled','message':'Stopped'}),flush=True)
""",encoding="utf-8")
    monkeypatch.setattr(backstage_bridge,"backstage_paths",lambda root:(Path(sys.executable),fake))
    apply_theme(app,"george_foreman")
    dialog=GenerationDialog(None,Image.new("RGB",(6,6),"white"),{},root=tmp_path)
    QTimer.singleShot(200,dialog.reject)
    assert dialog.exec()==QDialog.DialogCode.Rejected
    assert dialog.cancelled and dialog.result_image is None
    assert not dialog.workdir.exists()
    apply_theme(app,"art_deco")

@pytest.mark.parametrize("cancel_job",[False,True])
def test_backend_mocked_comfy_roundtrip(adapter,tmp_path,monkeypatch,capsys,cancel_job):
    import types
    root=tmp_path/"backstage";root.mkdir()
    comfy=tmp_path/"ComfyUI";comfy.mkdir()
    work=tmp_path/"job";work.mkdir()
    (work/"request.json").write_text(json.dumps({"mode":"none","references":[],"instructions":"Clean jaw"}))
    Image.new("RGB",(8,8),"white").save(work/"source.png")
    (comfy/"output").mkdir()
    Image.new("RGB",(8,8),"black").save(comfy/"output"/"generated.png")
    monkeypatch.setattr(adapter,"ROOT",root);monkeypatch.setattr(adapter,"COMFY",comfy)
    monkeypatch.setitem(sys.modules,"flux_audition",types.SimpleNamespace(build_workflow=workflow,BASE_URL="http://127.0.0.1:8188"))
    calls=[]
    class Response:
        ok=True
        def __init__(self,data):self.data=data
        def raise_for_status(self):pass
        def json(self):return self.data
    class Session:
        trust_env=True
        def get(self,url,timeout,allow_redirects=True):
            if url.endswith("/system_stats"):return Response({})
            assert url.endswith("/history/job123")
            return Response({"job123":{"status":{"status_str":"success"},"outputs":{"9":{"images":[{"type":"output","filename":"generated.png"}]}}}})
        def post(self,url,json,timeout,allow_redirects=True):
            calls.append((url,json))
            if url.endswith("/prompt"):
                assert json["prompt"]["54"]["inputs"]["image"].startswith("understudy/")
                if cancel_job:(work/"cancel").touch()
                return Response({"prompt_id":"job123"})
            assert url.endswith("/queue")
            return Response({})
        def close(self):pass
    monkeypatch.setitem(sys.modules,"requests",types.SimpleNamespace(Session=Session,RequestException=OSError))
    class Socket:
        def settimeout(self,timeout):pass
        def recv(self):return json.dumps({"type":"progress","data":{"prompt_id":"job123","node":"7","value":2,"max":20}})
        def close(self):pass
    monkeypatch.setitem(sys.modules,"websocket",types.SimpleNamespace(create_connection=lambda *a,**k:Socket(),WebSocketTimeoutException=TimeoutError,WebSocketException=OSError))
    adapter.run(work/"request.json")
    report=capsys.readouterr().out
    if cancel_job:
        assert not (work/"result.png").exists()
        assert calls[-1][1]=={"delete":["job123"]}
        assert '"event": "cancelled"' in report
        assert not any(url.endswith("/interrupt") for url,_ in calls)
    else:
        assert (work/"result.png").exists()
        assert '"event": "progress"' in report
        assert '"event": "result"' in report
        assert len(list((root/"output").glob("*.png")))==1
