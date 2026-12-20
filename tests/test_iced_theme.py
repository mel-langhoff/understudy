import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication
from PIL import Image
from understudy2.app import Window
from understudy2.themes.appearance import apply_theme

def test_live_switch_keeps_edits_and_glass():
    app=QApplication.instance() or QApplication([])
    apply_theme(app,"art_deco")
    w=Window(demo=False);s=w.current()
    s.project.photo=Image.new("RGB",(80,120),"red")
    s.project.change(Image.new("RGB",(80,120),"black"))
    s.sync();s.sizebox.setCurrentText("8 × 10");s.sliders["brightness"].setValue(130)
    s.binary.setChecked(True)
    before=s.preview.tobytes()
    apply_theme(app,"george_foreman")
    assert w.current() is s
    assert s.sizebox.currentText()=="8 × 10" and s.dirty
    assert s.sliders["brightness"].value()==130 and s.binary.isChecked()
    assert s.preview.tobytes()==before
    assert s.iced_glass.ink is not None and s.iced_stack.ink is not None
    w.resize(1450,860);w.show();app.processEvents();assert not w.grab().isNull()
    apply_theme(app,"art_deco")
    assert w.current() is s and s.preview.tobytes()==before
    assert s.iced_glass is None
    w.hide();w.deleteLater()
