import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from understudy2.themes import appearance as a
from understudy2.app import Window,Splash

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])

def test_persistence_and_default(app,tmp_path):
    store=QSettings(str(tmp_path/"settings.ini"),QSettings.Format.IniFormat)
    assert a.restore_theme(app,store)=="art_deco"
    a.apply_theme(app,"george_foreman",store)
    assert a.is_foreman()
    assert a.restore_theme(app,store)=="george_foreman"
    assert "DIAMOND_PATH" not in app.styleSheet()
    with pytest.raises(ValueError): a.apply_theme(app,"other",store)
    store.setValue(a.KEY,"invalid")
    assert a.restore_theme(app,store)=="art_deco"

def test_spinner_frames(app):
    car=a.SpinnerEscalade()
    car.resize(600,230)
    assert not car.car.isNull()
    car.show(); app.processEvents()
    before=car.grab().toImage()
    car.tick()
    after=car.grab().toImage()
    assert before!=after
    assert car.timer.isActive()
    car.hide()
    assert not car.timer.isActive()

def test_grill_progress(app):
    bar=a.GrillProgress();bar.resize(420,90)
    before=bar.grab().toImage()
    bar.setValue(50)
    assert bar.value()==50
    assert before!=bar.grab().toImage()
    bar.setValue(100)
    assert bar.value()==100

def test_window_preserves_tab(app):
    a.apply_theme(app,"art_deco")
    window=Window(demo=False)
    tab=window.tabs.currentWidget()
    a.apply_theme(app,"george_foreman")
    assert window.tabs.currentWidget() is tab
    assert any(action.text()=="Appearance" for action in window.menuBar().actions())
    splash=Splash()
    assert splash.grill is not None
    splash.show();app.processEvents();splash.grab();splash.hide()
    window.show();app.processEvents();window.grab();window.hide()
    a.apply_theme(app,"art_deco")
