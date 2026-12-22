"""Non-destructive source-photo isolation in the Studio."""
from pathlib import Path
import sys
import tempfile

from PIL import Image
from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout

from .background_worker import validate_isolated


def worker_command(source, destination):
    return sys.executable, ["-u", "-m", "understudy2.background_worker", str(source), str(destination)]


class BackgroundDialog(QDialog):
    def __init__(self, parent, photo):
        super().__init__(parent)
        self.setWindowTitle("Remove background")
        self.setMinimumWidth(400)
        self.photo = photo
        self.temp = tempfile.TemporaryDirectory(prefix="understudy-background-")
        self.directory = Path(self.temp.name)
        self.source = self.directory / "source.png"
        self.destination = self.directory / "isolated.png"
        photo.convert("RGB").save(self.source)
        self.result_image = None
        self.failure = ""
        self.cancelled = False
        self.started = False
        self.completed = False
        self.log = ""
        layout = QVBoxLayout(self)
        self.status = QLabel("Isolating subject with your local U²-Net model…")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        layout.addWidget(self.bar)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        layout.addWidget(self.cancel_button)
        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(Path(__file__).resolve().parents[1]))
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_log)
        self.process.finished.connect(self.on_finished)
        self.process.errorOccurred.connect(self.on_error)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.started and not self.completed:
            self.started = True
            program, arguments = worker_command(self.source, self.destination)
            self.process.start(program, arguments)

    def read_log(self):
        self.log = (self.log + bytes(self.process.readAllStandardOutput()).decode(
            "utf-8", errors="replace"))[-4000:]

    def on_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.failure = self.process.errorString()
            self.on_finished(1, QProcess.ExitStatus.CrashExit)

    def on_finished(self, code, status):
        if self.completed:
            return
        self.completed = True
        self.read_log()
        try:
            if not self.cancelled and code == 0 and status == QProcess.ExitStatus.NormalExit:
                try:
                    with Image.open(self.destination) as image:
                        self.result_image = validate_isolated(self.photo, image.copy())
                except Exception as error:
                    self.failure = str(error)
                else:
                    super().accept()
                    return
            if not self.cancelled:
                self.failure = self.failure or self.log.strip() or "Background removal failed."
            super().reject()
        finally:
            self.temp.cleanup()

    def reject(self):
        if self.completed:
            super().reject()
            return
        self.cancelled = True
        self.cancel_button.setEnabled(False)
        self.status.setText("Cancelling…")
        if self.process.state() == QProcess.ProcessState.NotRunning:
            self.on_finished(1, QProcess.ExitStatus.CrashExit)
        else:
            self.process.kill()


def remove_for_studio(studio):
    project = studio.project
    if project.photo is None:
        return studio.message("Open a photograph first.")
    if project.isolated_photo is not None and not project.manual_only:
        project.use_isolated = True
    else:
        try:
            dialog = BackgroundDialog(studio, project.photo)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                if dialog.failure and not dialog.cancelled:
                    studio.message(dialog.failure)
                return
            project.set_isolated(dialog.result_image)
            project.manual_only = False
        except Exception as error:
            return studio.message(str(error))
    studio.dirty = True
    studio.sync()


def restore_for_studio(studio):
    if studio.project.use_isolated:
        studio.project.use_isolated = False
        studio.dirty = True
        studio.sync()


def add_eraser_buttons(studio, layout, button):
    studio.remove_background_button = button("Remove Background", lambda: remove_for_studio(studio))
    studio.restore_background_button = button("Restore Background", lambda: restore_for_studio(studio))
    layout.addWidget(studio.remove_background_button)
    layout.addWidget(studio.restore_background_button)


def sync_eraser(studio):
    project = studio.project
    studio.remove_background_button.setEnabled(project.photo is not None and not project.use_isolated)
    studio.restore_background_button.setEnabled(project.use_isolated)
    studio.remove_background_button.setToolTip("Reuse the isolated subject" if project.isolated_photo is not None and not project.manual_only
                                               else "Remove background locally using U²-Net")
    studio.original.set_image(project.source_preview())
