import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
from PIL import Image, ImageDraw
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
from understudy2.refinement import frame, Brush, clean, SIZES
from understudy2.refine_ui import Retouch
from understudy2.core import Project
from understudy2.app import Window
from understudy2.themes.appearance import apply_theme

def sample():
    photo = Image.new("RGB",(360,480),"red")
    cut = Image.new("RGBA",photo.size)
    ImageDraw.Draw(cut).rectangle((0,45,99,244),fill="red")
    p = Project("Test",photo,Image.new("RGB",photo.size,"white"))
    p.set_isolated(cut)
    return p

@pytest.mark.parametrize("size",SIZES)
def test_frame(size):
    im = frame(sample().isolated_photo,size,10)
    a,b = map(int,size.split(" × "))
    assert im.width*b == im.height*a
    x,y,r,d = im.getchannel("A").getbbox()
    assert abs(x+r-im.width)<=1 and abs(y+d-im.height)<=1
    assert x>=int(.1*im.width) and y>=int(.1*im.height)

def test_mask_restore_and_history():
    p = sample()
    b = Brush(p.isolated_photo,p.photo)
    b.begin()
    b.line((12,100),(350,100),7,False)
    b.finish()
    assert b.data.getpixel((48,100))==0
    b.step()
    assert b.data.getpixel((48,100))==255
    b.step(False)
    assert b.data.getpixel((48,100))==0
    b.begin()
    b.line((331,100),(331,100),1,True)
    b.finish()
    assert b.image().getpixel((331,100))==(255,0,0,255)
    assert p.isolated_photo.getpixel((331,100))[3]==0

def test_cleanup():
    im = Image.new("RGB",(60,60),"#dddddd")
    im.putpixel((10,10),(0,0,0))
    assert clean(im,128,0).getpixel((10,10))==(0,0,0)
    assert clean(im,128,2).getpixel((10,10))==(255,255,255)
    assert clean(im,230,0).getpixel((0,0))==(0,0,0)
    assert im.getpixel((0,0))==(221,221,221)

def test_project(tmp_path):
    p = sample()
    p.frame_margin,p.auto_frame,p.frame_size = 14,True,"8 × 10"
    path = tmp_path/"a.understudy"
    p.save(path)
    q = Project.read(path)
    assert q.frame_size=="8 × 10" and q.frame_margin==14 and q.auto_frame
    assert q.generation_photo().getpixel((0,50))==(255,255,255)
    assert q.generation_photo().getpixel((192,240))==(255,0,0)
    assert q.isolated_photo.size==q.photo.size
    q.set_photo(p.photo)
    assert not q.auto_frame and not q.use_isolated

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])

@pytest.mark.parametrize("theme",["art_deco","george_foreman"])
def test_studio(app,theme):
    apply_theme(app,theme)
    win=Window(demo=False)
    try:
        s=win.add_project(sample())
        assert s.cutout_tool.isEnabled() and s.ink_tool.isEnabled()
        d=Retouch(s,True)
        d.show()
        app.processEvents()
        v=d.surface
        v.fit()
        v.grab()
        pt=v.mapFromScene(QPointF(40,120))
        QTest.mouseClick(v.viewport(),Qt.MouseButton.LeftButton,pos=pt)
        assert d.model.data.getpixel((40,120))==0
        d.back.click()
        assert d.model.data.getpixel((40,120))==255
        d.forward.click()
        d.center.setChecked(True)
        d.compare.setChecked(True)
        assert v.preview is not None
        d.accept()
        assert s.project.auto_frame and s.project.isolated_photo.getpixel((40,120))[3]==0
        s.sizebox.setCurrentText("6 × 4")
        assert s.project.generation_photo().size==(480,320)
        d=Retouch(s,False)
        d.show()
        app.processEvents()
        v=d.surface
        v.fit()
        d.size_px.setValue(15)
        QTest.mouseClick(v.viewport(),Qt.MouseButton.LeftButton,pos=v.mapFromScene(QPointF(100,100)))
        assert d.model.data.getpixel((100,100))==(0,0,0)
        d.apply_clean()
        d.accept()
        assert s.project.stencil.getpixel((100,100))==(0,0,0)
        s.undo()
        assert s.project.stencil.getpixel((100,100))==(255,255,255)
        d=Retouch(s,True)
        d.center.setChecked(False)
        d.reject()
        assert s.project.auto_frame
    finally:
        win.deleteLater()
        apply_theme(app,"art_deco")

def test_manual_then_ai(app,monkeypatch):
    from understudy2 import background_eraser
    from PySide6.QtWidgets import QDialog
    w=Window(demo=False)
    s=w.add_project(Project("Manual",sample().photo))
    d=Retouch(s,True)
    d.accept()
    assert s.project.manual_only
    s.restore_background_button.click()
    class Fake:
        def __init__(self,*args):
            self.result_image=sample().isolated_photo
        def exec(self):
            return QDialog.DialogCode.Accepted
    monkeypatch.setattr(background_eraser,"BackgroundDialog",Fake)
    s.remove_background_button.click()
    assert not s.project.manual_only and s.project.use_isolated
    assert s.project.isolated_photo.getpixel((350,400))[3]==0
    w.deleteLater()
