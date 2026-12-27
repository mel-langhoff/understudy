import json
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import understudy_managed_worker as w
import understudy_stage_manager as ui


class Client:
    def __init__(self, block=False, fail_finish=False):
        self.calls = []
        self.block = block
        self.fail_finish = fail_finish
    def acquire(self, application, workload, wait):
        self.calls.append(("acquire", application, workload, wait))
        if self.block:
            raise RuntimeError("busy")
        return {"id": "job-1"}
    def finish(self, job_id):
        self.calls.append(("finish", job_id))
        if self.fail_finish:
            raise RuntimeError("connection lost")


@pytest.fixture
def setup(tmp_path, monkeypatch):
    back = tmp_path / "backstage"
    back.mkdir()
    script = back / "understudy_generate.py"
    script.write_text("import sys\nprint('original executed')\nsys.exit(0)\n")
    request = back / "request.json"
    request.write_text("{}")
    (back / "stencil_lab").mkdir()
    (back / "stencil_lab" / "__init__.py").write_text("")
    (back / "stencil_lab" / "studio.py").write_text("print('lab executed')\n")
    monkeypatch.chdir(back)
    monkeypatch.setattr(w, "ROOT", tmp_path)
    return back, ["-u", str(script), "--request", str(request)]


def invoke(setup, client, **kwargs):
    back, args = setup
    return w.managed("single", args, lambda: client, backstage=back, **kwargs)


def test_success(setup, capsys):
    c = Client()
    assert invoke(setup, c, idle_check=lambda: True) == 0
    assert c.calls == [("acquire", "Understudy", "generation", 0), ("finish", "job-1")]
    output = capsys.readouterr().out
    assert "original executed" in output
    events = [json.loads(s.split("\t", 1)[1]) for s in output.splitlines() if s.startswith("UNDERSTUDY\t")]
    assert any("released" in e["message"] for e in events)


def test_blocked(setup, capsys):
    c = Client(block=True)
    assert invoke(setup, c, runner=lambda *a: pytest.fail("ran without lease")) == 1
    assert "busy" in capsys.readouterr().out


@pytest.mark.parametrize("code", [1, 2])
def test_failure_keeps_lease(setup, code):
    c = Client()
    assert invoke(setup, c, runner=lambda *a: code, idle_check=lambda: True) == code
    assert len(c.calls) == 1


def test_busy_queue_keeps_lease(setup):
    c = Client()
    assert invoke(setup, c, idle_check=lambda: False) == 0
    assert len(c.calls) == 1
    assert "lease not released" in (setup[0].parent / "understudy-stage-manager.log").read_text()


def test_cancel_keeps_lease(setup):
    c = Client()
    def runner(*a):
        (setup[0] / "cancel").touch()
        return 0
    assert invoke(setup, c, runner=runner, idle_check=lambda: True) == 0
    assert len(c.calls) == 1


def test_pre_cancel_does_not_acquire(setup):
    (setup[0] / "cancel").touch()
    c = Client()
    assert invoke(setup, c) == 0
    assert c.calls == []


def test_finish_timeout_does_not_retry(setup):
    c = Client(fail_finish=True)
    assert invoke(setup, c, idle_check=lambda: True) == 0
    assert len(c.calls) == 2


def test_unknown_command(setup):
    c = Client()
    assert w.managed("single", ["evil.py"], lambda: c, backstage=setup[0]) == 1
    assert c.calls == []


def test_lab(setup, capsys):
    c = Client()
    assert w.managed("lab", ["-u", "-m", "stencil_lab.studio"], lambda: c,
                     backstage=setup[0], idle_check=lambda: True) == 0
    assert "lab executed" in capsys.readouterr().out
    assert c.calls[-1] == ("finish", "job-1")


@pytest.mark.parametrize("mode", ["single", "lab"])
def test_qprocess_routing(mode):
    class Fake:
        def start(self, program, arguments, *args):
            return program, arguments, args
    process = ui.process_class(mode, Fake)()
    program, args, extra = process.start("python.exe", ["-u", "original.py"], 123)
    assert program == "python.exe"
    assert args == ["-u", str(ui.WORKER), mode, "--", "-u", "original.py"]
    assert extra == (123,)


def test_real_qprocess():
    from PySide6.QtCore import QCoreApplication, QProcess
    app = QCoreApplication.instance() or QCoreApplication([])
    process = ui.process_class("single", QProcess)()
    assert isinstance(process, QProcess)
    assert process.state() == QProcess.ProcessState.NotRunning
