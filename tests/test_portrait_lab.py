import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication,QDialog
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
from understudy2 import portrait_lab as lab
from understudy2.app import Window
from understudy2.backstage_bridge import GenerationOptions, GenerationDialog
from understudy2.themes.appearance import apply_theme

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])

def test_lift():
    p=Image.new("RGB",(200,200),(41,42,43))
    q=lab.lift(p,(60,60,140,140),40)
    assert q.getpixel((100,100))[0]>41
    assert p.getpixel((0,0))==q.getpixel((0,0))==p.getpixel((100,100))
    assert lab.lift(p,None,10).tobytes()==p.tobytes()

def test_references(tmp_path):
    module=Path(__file__).resolve().parents[2]/"backstage"/"understudy_reference_filter.py"
    spec=importlib.util.spec_from_file_location("test_filter_impl",module)
    f=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(f)
    paths=[]
    for n,color in enumerate(["red","red","white"]):
        path=tmp_path/f"{n}.png"
        Image.new("RGB",(100,100),color).save(path)
        paths.append(path)
    assert f.distinct(paths,2)==[paths[0],paths[2]]

def test_approved(tmp_path):
    im=Image.new("RGB",(40,40),"gray")
    assert "gray shading" in lab.critique(im)
    folder=lab.save_pair(im,("Trial",im,{"references":["private-path"]},im,[]),tmp_path)
    assert (folder/"approved.png").is_file()
    assert "private-path" not in (folder/"settings.json").read_text()

@pytest.mark.parametrize("theme",["art_deco","george_foreman"])
def test_three_jobs_and_review(theme,app,monkeypatch):
    apply_theme(app,theme)
    w=Window(False)
    s=w.current()
    s.project.set_photo(Image.new("RGB",(320,400),"#282828"))
    s.sync()
    o=GenerationOptions(s)
    o.show()
    app.processEvents()
    assert lab.plan(o,o.photo)[0][0]=="Classic"
    o.subject.setCurrentIndex(1)
    o.trial.setCurrentIndex(2)
    app.processEvents()
    with pytest.raises(ValueError):
        lab.plan(o,o.photo)
    a=o.focus.area()
    QTest.mousePress(o.focus,Qt.MouseButton.LeftButton,pos=a.center()-QPoint(40,40))
    QTest.mouseRelease(o.focus,Qt.MouseButton.LeftButton,pos=a.center()+QPoint(40,40))
    o.grab()
    runs=lab.plan(o,o.photo)
    assert len(runs)==3 and runs[1][1].tobytes()!=runs[2][1].tobytes()
    assert "jaw" in runs[1][2]["guided_text"]
    seen=[]
    class Job(QDialog):
        def __init__(self,studio,source,request):
            super().__init__(studio)
            seen.append(request)
            self.selected_paths=["example.png"]
            self.sampler_seed=987
            self.reference_names=["example.png"]
            self.result_image=Image.new("RGB",(10,10),(len(seen),0,0))
        def exec(self):
            return QDialog.DialogCode.Accepted
    def review(self):
        self.show()
        app.processEvents()
        self.grab()
        self.pick(1)
        return self.result()
    monkeypatch.setattr(lab.Review,"exec",review)
    lab.generate(s,o,Job)
    assert seen[2]["fixed_seed"]==987 and seen[1]["references"]==["example.png"]
    assert s.project.stencil.getpixel((1,1))==(2,0,0)
    s.undo()
    assert s.project.stencil is None
    w.deleteLater()
    apply_theme(app,"art_deco")
