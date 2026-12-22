import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys
from pathlib import Path
from types import ModuleType
from PIL import Image
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog
from understudy2.core import Project
from understudy2 import background_worker, background_eraser
from understudy2.app import Window
from understudy2.themes.appearance import apply_theme


def sample():
    photo = Image.new("RGB", (12, 12), "red")
    isolated = Image.new("RGBA", photo.size, (0, 0, 0, 0))
    isolated.putpixel((6, 6), (10, 20, 30, 255))
    return photo, isolated


def test_preserve_original_and_flatten_for_generation(tmp_path):
    photo, isolated = sample()
    p = Project("Biggie", photo)
    p.set_isolated(isolated)
    assert p.photo.tobytes() == photo.tobytes()
    assert p.generation_photo().getpixel((0, 0)) == (255, 255, 255)
    assert p.generation_photo().getpixel((6, 6)) == (10, 20, 30)
    assert p.source_preview().tobytes() != p.generation_photo().tobytes()
    path = tmp_path / "project.understudy"
    p.save(path)
    q = Project.read(path)
    assert q.use_isolated
    assert q.photo.tobytes() == photo.tobytes()
    assert q.isolated_photo.tobytes() == isolated.tobytes()
    q.use_isolated = False
    assert q.generation_photo().tobytes() == photo.tobytes()
    q.save(path)
    r = Project.read(path)
    assert not r.use_isolated and r.isolated_photo is not None
    r.set_photo(Image.new("RGB", (5, 5), "blue"))
    assert r.isolated_photo is None and not r.use_isolated


@pytest.mark.parametrize("image", [
    Image.new("RGBA", (12, 12)),
    Image.new("RGBA", (4, 4), "black"),
    Image.new("RGB", (12, 12), "black"),
])
def test_invalid_isolation(image):
    photo, _ = sample()
    p = Project(photo=photo)
    with pytest.raises(ValueError):
        p.set_isolated(image)
    assert not p.use_isolated


@pytest.mark.parametrize("modern", [False, True])
def test_worker_uses_existing_model_and_never_downloads(tmp_path, monkeypatch, modern):
    photo, isolated = sample()
    rembg = ModuleType("rembg")
    sessions = ModuleType("rembg.sessions")
    u2net = ModuleType("rembg.sessions.u2net")
    class U2netSession:
        @classmethod
        def u2net_home(cls):
            return str(tmp_path)

        @classmethod
        def download_models(cls):
            raise AssertionError("Network download attempted")

    cache_dir = tmp_path / "models" / "u2net" if modern else tmp_path
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache = cache_dir / "u2net.onnx"
    if modern:
        U2netSession.model_dir = classmethod(lambda cls: str(cache_dir))
        U2netSession.resolve_existing = classmethod(lambda cls, fname: str(cache) if cache.exists() else None)

    def new_session(name, providers):
        assert name == "u2net"
        assert providers == ["CPUExecutionProvider"]
        assert U2netSession.download_models() == str(cache)
        return object()

    u2net.U2netSession = U2netSession
    rembg.new_session = new_session
    rembg.remove = lambda im, session: isolated
    for name, module in [("rembg", rembg), ("rembg.sessions", sessions), ("rembg.sessions.u2net", u2net)]:
        monkeypatch.setitem(sys.modules, name, module)
    with pytest.raises(FileNotFoundError):
        background_worker.remove_background(photo)
    cache.write_bytes(b"mock local weights")
    assert background_worker.remove_background(photo).tobytes() == isolated.tobytes()


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_buttons_and_theme_switch(app, monkeypatch, tmp_path):
    photo, isolated = sample()
    class FakeDialog:
        def __init__(self, parent, source):
            self.result_image = isolated

        def exec(self):
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(background_eraser, "BackgroundDialog", FakeDialog)
    apply_theme(app, "art_deco")
    w = Window(demo=False)
    studio = w.current()
    try:
        assert not studio.remove_background_button.isEnabled()
        studio.project.set_photo(photo)
        studio.sync()
        studio.remove_background_button.click()
        assert studio.project.use_isolated
        assert studio.restore_background_button.isEnabled()
        assert not studio.remove_background_button.isEnabled()
        apply_theme(app, "george_foreman")
        w.refresh_iced_layout()
        assert studio.project.use_isolated and studio.restore_background_button.isEnabled()
        studio.restore_background_button.click()
        assert not studio.project.use_isolated
        studio.remove_background_button.click()  # reuse cached cutout
        studio.copy_photo()
        assert studio.project.stencil.getpixel((0, 0)) == (255, 255, 255)
        path = tmp_path / "another.png"
        photo.save(path)
        studio.import_file("photo", str(path))
        assert not studio.project.use_isolated and studio.project.isolated_photo is None
    finally:
        w.deleteLater()
        apply_theme(app, "art_deco")


@pytest.mark.parametrize("mode", ["success", "failure", "cancel"])
def test_real_worker_process_dialog(app, tmp_path, monkeypatch, mode):
    photo, _ = sample()
    script = tmp_path / "fake_worker.py"
    script.write_text("""import sys,time
from PIL import Image
mode, src, dst = sys.argv[1:]
if mode == 'cancel':
    time.sleep(20)
elif mode == 'failure':
    sys.stderr.write('Mock model failure')
    sys.exit(1)
else:
    with Image.open(src) as im:
        im = im.convert('RGBA')
        im.putpixel((0, 0), (0, 0, 0, 0))
        im.save(dst)
""", encoding="utf-8")
    monkeypatch.setattr(background_eraser, "worker_command",
                        lambda src, dst: (sys.executable, [str(script), mode, str(src), str(dst)]))
    dialog = background_eraser.BackgroundDialog(None, photo)
    if mode == "cancel":
        QTimer.singleShot(200, dialog.reject)
    result = dialog.exec()
    if mode == "success":
        assert result == QDialog.DialogCode.Accepted
        assert dialog.result_image.getpixel((0, 0))[3] == 0
    else:
        assert result == QDialog.DialogCode.Rejected
        assert dialog.result_image is None
        if mode == "failure":
            assert "Mock model failure" in dialog.failure
        else:
            assert dialog.cancelled
    assert not dialog.directory.exists()
