"""Run Backstage using its own Python environment without blocking the Qt GUI."""
import json
import tempfile
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, QTimer
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QLabel, QHBoxLayout, QPushButton,
    QPlainTextEdit, QProgressBar, QSpinBox, QVBoxLayout, QMessageBox,
)

from .core import load_image
from .themes.appearance import is_foreman, loading_widgets

DEFAULT_BACKSTAGE = Path(__file__).resolve().parents[2] / "backstage"
PREFIX = "UNDERSTUDY\t"


def backstage_paths(root=DEFAULT_BACKSTAGE):
    root = Path(root)
    options = [root / ".venv" / "Scripts" / "python.exe", root / ".venv" / "bin" / "python"]
    python = next((p for p in options if p.is_file()), None)
    script = root / "understudy_generate.py"
    if not python or not script.is_file():
        raise FileNotFoundError(f"Backstage Python or integration adapter not found in {root}. Run the integration installer first.")
    return python, script


class GenerationOptions(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Generate stencil · Backstage")
        self.photo = parent.project.generation_photo()
        self.references = []
        outer = QHBoxLayout(self)
        layout = QVBoxLayout()
        outer.addLayout(layout,1)
        from .portrait_lab import setup
        setup(self, layout, self.photo)
        layout.addWidget(QLabel("Artistic references"))
        self.mode = QComboBox()
        self.mode.addItems(["No references", "Choose stencil images", "Casting Director (automatic)"])
        layout.addWidget(self.mode)
        self.count = QSpinBox()
        self.count.setRange(1, 6)
        self.count.setValue(3)
        self.count.setPrefix("Automatic references: ")
        layout.addWidget(self.count)
        self.pick = QPushButton("Select reference stencils…")
        self.pick.clicked.connect(self.choose)
        layout.addWidget(self.pick)
        self.selected = QLabel("")
        self.selected.setWordWrap(True)
        layout.addWidget(self.selected)
        layout.addWidget(QLabel("Additional artistic instructions (optional)"))
        self.instructions = QPlainTextEdit()
        self.instructions.setPlaceholderText("e.g. preserve the chin outline; simplify fine background detail")
        layout.addWidget(self.instructions, 1)
        row = QHBoxLayout()
        start = QPushButton("Generate")
        start.setObjectName("primary")
        start.clicked.connect(self.validate)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        row.addWidget(start)
        layout.addLayout(row)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.pick.setVisible(self.mode.currentIndex() == 1)
        self.selected.setVisible(self.mode.currentIndex() == 1)
        self.count.setVisible(self.mode.currentIndex() == 2)
        self.selected.setText(", ".join(Path(p).name for p in self.references) or "No stencils selected")

    def choose(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select up to six style stencils",
            str(DEFAULT_BACKSTAGE / "datasets" / "references"), "Images (*.png *.jpg *.jpeg *.webp)")
        if len(files) > 6:
            QMessageBox.warning(self, "References", "Please choose up to six stencils.")
            return
        if files:
            self.references = list(dict.fromkeys(files))
        self.refresh()

    def validate(self):
        if self.subject.currentIndex() and self.trial.currentIndex()==2 and not (self.focus.region and self.amount.value()):
            QMessageBox.information(self,"Shadow lift","Drag over the face or chin and set shadow lift above zero.")
            return
        if self.mode.currentIndex() == 1 and not self.references:
            QMessageBox.information(self, "References", "Select at least one stencil or switch to No references.")
            return
        self.accept()

    def request(self):
        mode = ["none", "manual", "automatic"][self.mode.currentIndex()]
        return {"mode": mode, "references": self.references if mode == "manual" else [],
                "count": self.count.value(), "instructions": self.instructions.toPlainText()}


class GenerationDialog(QDialog):
    """One job, owned by its source project. Qt continues painting during the subprocess."""
    def __init__(self, parent, photo, options, root=DEFAULT_BACKSTAGE):
        super().__init__(parent)
        self.setWindowTitle("Pimp My Pic" if is_foreman() else "Generating stencil")
        self.resize(620, 330)
        self.python, self.script = backstage_paths(root)
        # Freeze model choices at submission; the queue may supply its own snapshot.
        from .opening_night.models import settings
        options = dict(options)
        if "model_options" not in options:
            options["model_options"] = settings()
        self.temp = tempfile.TemporaryDirectory(prefix="understudy-job-")
        self.workdir = Path(self.temp.name)
        photo.convert("RGB").save(self.workdir / "source.png")
        self.request_path = self.workdir / "request.json"
        self.request_path.write_text(json.dumps(options), encoding="utf-8")
        self.result_image = None
        self.result_seen = False
        self.reference_names = []
        self.selected_paths = []
        self.sampler_seed = None
        self.prompt_id = None
        self.prompt_base = None
        self.result_event = {}
        self.cancelled = False
        self.failure = ""
        self._done = False
        self.buffer = ""
        self.stderr = ""
        self._layout = QVBoxLayout(self)
        self.status = QLabel("Starting Backstage…")
        self.status.setWordWrap(True)
        self._layout.addWidget(self.status)
        if is_foreman():
            self.bar = loading_widgets(self._layout)
        else:
            self.bar = QProgressBar()
            self._layout.addWidget(self.bar)
        self.bar.setRange(0,100)
        self.bar.setValue(0)
        self.bar.setVisible(False) # no fake percent before sampler reports actual steps
        self.cast = QLabel("")
        self.cast.setWordWrap(True)
        self._layout.addWidget(self.cast)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        self._layout.addWidget(self.cancel_button)
        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(root))
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PYTHONUNBUFFERED", "1")
        environment.insert("HF_HUB_OFFLINE", "1")
        environment.insert("TRANSFORMERS_OFFLINE", "1")
        self.process.setProcessEnvironment(environment)
        self.process.readyReadStandardOutput.connect(self.read_output)
        self.process.readyReadStandardError.connect(self.read_error)
        self.process.finished.connect(self._on_finished)
        self.process.errorOccurred.connect(self.process_error)

    def showEvent(self, event):
        super().showEvent(event)
        if self.process.state() == QProcess.ProcessState.NotRunning and not self._done:
            self.process.start(str(self.python), ["-u", str(self.script), "--request", str(self.request_path)])

    def read_error(self):
        self.stderr = (self.stderr + bytes(self.process.readAllStandardError()).decode("utf-8", errors="replace"))[-2000:]

    def read_output(self):
        self.buffer += bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            self.handle(line.strip())
        self.buffer = self.buffer[-65536:]

    def handle(self, line):
        if not line.startswith(PREFIX):
            return
        try:
            event = json.loads(line[len(PREFIX):])
        except ValueError:
            return
        kind = event.get("event")
        if kind == "status":
            self.status.setText(event["message"])
        elif kind == "recipe":
            self.selected_paths = event.get("paths",[])
            self.sampler_seed = event.get("seed")
        elif kind == "references":
            self.reference_names = event.get("names",[])
            self.cast.setText("References: " + (", ".join(event.get("names", [])) or "none"))
        elif kind == "progress" and not self.cancelled:
            step, total = event["step"], event["total"]
            if total > 0 and 0 <= step <= total:
                self.bar.show()
                self.bar.setValue(int(100 * step / total))
                self.status.setText(f"Sampling step {step} of {total}" + (" · decoding next" if step == total else ""))
        elif kind == "submitted":
            self.prompt_id = event.get("prompt_id")
            self.prompt_base = event.get("base")
        elif kind == "result":
            self.result_event = event
            self.result_seen = True
        elif kind == "error":
            self.failure = event.get("message", "Generation failed.")
        elif kind == "cancelled":
            self.cancelled = True
            self.status.setText(event.get("message", "Cancelled."))

    def process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.failure = self.process.errorString()
            self._on_finished(1, QProcess.ExitStatus.CrashExit)

    def _on_finished(self, code, status):
        if self._done:
            return
        self.read_output()
        self.read_error()
        self._done = True
        try:
            if self.cancelled:
                self.failure = "Stopped waiting. If ComfyUI already started the job, it may still finish in its output folder."
                super().reject()
                return
            if code == 0 and status == QProcess.ExitStatus.NormalExit and self.result_seen:
                try:
                    self.result_image = load_image(self.workdir / "result.png")
                except Exception as error:
                    self.failure = f"Could not open generated stencil: {error}"
                else:
                    self.bar.show()
                    self.bar.setValue(100)
                    super().accept()
                    return
            self.failure = self.failure or self.stderr.strip() or "Backstage stopped without producing a stencil."
            super().reject()
        finally:
            self.temp.cleanup()

    def reject(self):
        if self._done:
            super().reject()
            return
        self.cancelled = True
        (self.workdir / "cancel").touch()
        self.cancel_button.setEnabled(False)
        self.status.setText("Stopping this request. An already-running ComfyUI job may continue.")
        # Bound the GUI wait if the worker is busy loading models or blocked on local I/O.
        QTimer.singleShot(20000, self.force_stop)

    def force_stop(self):
        if not self._done and self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()

def generate_for_studio(studio):
    if studio.project.photo is None:
        studio.message("Open a photograph before generating.")
        return
    try:
        backstage_paths()
        options = GenerationOptions(studio)
        from .portrait_lab import generate
        try:
            if options.exec() == QDialog.DialogCode.Accepted:
                generate(studio, options, GenerationDialog)
        finally:
            options.deleteLater()
    except Exception as error:
        studio.message(str(error))
