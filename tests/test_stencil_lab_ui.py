import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import sys
import json
from PIL import Image
import pytest
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import QTimer
from understudy2.app import Window
from understudy2.core import Project
from understudy2.stencil_lab_ui import LabOptions, LabRun, LabReview, merge, commit

@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])

def test_options_and_merge(app,tmp_path):
    im=Image.new('RGB',(100,100),'white')
    options=LabOptions(None,im,tmp_path)
    options.mode.setCurrentIndex(2)
    assert options.request()['references']==0
    options.detail.setChecked(True)
    options.focus.region=(20,20,40,40)
    assert options.request()['detail']==[20,20,20,20]
    donor=Image.new('RGB',im.size,'black')
    result=merge(im,donor,(10,10,20,20))
    assert result.getpixel((10,10))==(0,0,0)
    assert result.getpixel((9,10))==(255,255,255)
    with pytest.raises(ValueError):
        merge(im,donor.resize((50,50)),(10,10,20,20))

def test_commit_undo(app):
    w=Window(demo=False)
    s=w.current()
    source=Image.new('RGB',(10,10),'blue')
    old=Image.new('RGB',(10,10),'white')
    s.project.set_photo(source)
    s.project.change(old)
    candidate=Image.new('RGB',(10,10),'black')
    commit(s,source,candidate)
    assert s.project.stencil.tobytes()==candidate.tobytes()
    s.undo()
    assert s.project.stencil.tobytes()==old.tobytes()
    assert s.project.photo.tobytes()==source.tobytes()
    w.deleteLater()

def test_worker_snapshot_and_review(app,tmp_path,monkeypatch):
    from understudy2 import stencil_lab_ui
    root=tmp_path/'backstage'
    package=root/'stencil_lab'
    package.mkdir(parents=True)
    (package/'__init__.py').touch()
    (package/'studio.py').write_text("""
import argparse,json
from pathlib import Path
from PIL import Image
p=argparse.ArgumentParser()
for k in ['source','output','request']:
    p.add_argument('--'+k,type=Path)
a=p.parse_args()
a.output.mkdir(parents=True)
(a.output/'run.json').write_text(json.dumps({'jobs':[{'label':'B'}]}))
with Image.open(a.source) as im:
    im.save(a.output/'B.png')
""")
    monkeypatch.setattr(stencil_lab_ui,'paths',lambda _:sys.executable)
    old=root/'input'
    old.mkdir()
    Image.new('RGB',(10,10),'red').save(old/'old.png')
    source=Image.new('RGB',(25,31),'blue')
    run=LabRun(None,source,{},root)
    QTimer.singleShot(10000,run.reject)
    assert run.exec()==QDialog.DialogCode.Accepted, run.failure
    assert run.candidates['B'].tobytes()==source.tobytes()
    review=LabReview(None,source,run.candidates)
    review.pick(0)
    assert review.result_image.tobytes()==source.tobytes()
    assert (run.out/'B.png').is_file()
    run.deleteLater()
    review.deleteLater()
