import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PIL import Image,ImageDraw
import pytest
from PySide6.QtWidgets import QApplication
from understudy2 import tutor_engine as e
from understudy2.private_tutor import Tutor
from understudy2.app import Window
from understudy2.themes.appearance import apply_theme


def pair(n):
    im=Image.new("RGB",(120,120),(n,n,n))
    goal=Image.new("RGB",im.size,"white")
    ImageDraw.Draw(goal).rectangle((0,0,29,119),fill="black")
    return im,goal


def test_scan_swap(tmp_path):
    f=tmp_path/"pairs"/"3"
    f.mkdir(parents=True)
    src,target=pair(130)
    src.save(f/"c.png")
    target.save(f/"a.png")
    assert e.identify(f)[0].name=="c.png"
    assert e.scan(tmp_path,[f.parent])==(1,[])
    assert e.scan(tmp_path,[f.parent])==(0,[])
    orig=e.records(tmp_path)[0][0]
    new=e.swap(orig)
    assert e.photo(new/"target.png").getpixel((0,0))==(130,130,130)
    assert e.swap(new)==orig
    assert e.read(orig/"record.json")["state"]=="Review"


def test_train(tmp_path):
    src,target=pair(140)
    e.archive(tmp_path,src,target,"a","Approved")
    e.archive(tmp_path,src,Image.new("RGB",src.size,"black"),"b","Benchmark",attempt=src)
    with pytest.raises(ValueError):
        e.queue(tmp_path)
    e.archive(tmp_path,*pair(90),"c","Approved")
    e.archive(tmp_path,*pair(200),"d","Rejected")
    path=e.queue(tmp_path)
    e.train(tmp_path,path)
    model=e.read(tmp_path/"versions"/path.stem/"model.json")
    assert len(model["examples"])==1 and model["examples"][0]["ink"]==.25
    assert model["benchmarks"][0]["error"]==.75
    assert "adjusted_error" in model["benchmarks"][0]
    assert e.suggest(model,src,target)==128
    assert e.read(path)["status"]=="Complete"
    with pytest.raises(ValueError):
        e.train(tmp_path,path)


def test_stale(tmp_path):
    f,_=e.archive(tmp_path,*pair(110),"a","Approved")
    path=e.queue(tmp_path)
    r=e.read(f/"record.json")
    r["state"]="Rejected"
    e.write(f/"record.json",r)
    with pytest.raises(ValueError):
        e.train(tmp_path,path)
    assert e.read(path)["status"]=="Failed"


@pytest.mark.parametrize("theme",["art_deco","george_foreman"])
def test_interface(theme,tmp_path):
    app=QApplication.instance() or QApplication([])
    apply_theme(app,theme)
    w=Window(False)
    assert "Private Tutor" in [a.text() for a in w.menuBar().actions()]
    s=w.current()
    s.project.photo,s.project.stencil=pair(90)
    s.sync()
    t=Tutor(w,tmp_path)
    t.add()
    t.state.setCurrentText("Approved")
    t.notes.setPlainText("Good eyes")
    t.save_review()
    t.queue()
    e.train(tmp_path,t.paths[0])
    t.refresh()
    t.preview()
    assert s.binary.isChecked()
    assert t.rows[0][1]["note"]=="Good eyes"
    w.deleteLater()
    apply_theme(app,"art_deco")


def test_worker_signals(tmp_path):
    from PySide6.QtCore import QEventLoop,QTimer
    import sys
    app=QApplication.instance() or QApplication([])
    w=Window(False)
    t=Tutor(w,tmp_path)
    t.action="train"
    t.busy=True
    loop=QEventLoop()
    t.worker.finished.connect(loop.quit)
    QTimer.singleShot(8000,loop.quit)
    t.worker.start(sys.executable,["-c","pass"])
    loop.exec()
    assert not t.busy
    w.deleteLater()
