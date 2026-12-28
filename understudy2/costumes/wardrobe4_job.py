"""Qt modal progress; all backend work runs outside the GUI thread."""
import threading, queue, time
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QProgressBar, QPushButton

class Job(QDialog):
    def __init__(self,parent,task):
        super().__init__(parent)
        self.setWindowTitle("Costume Department · Creating artwork")
        self.setMinimumWidth(420)
        self.task=task; self.events=queue.Queue();self.flag=threading.Event();self.result=None;self.error=None;self._worker_finished=False
        layout=QVBoxLayout(self)
        self.status=QLabel("Checking backend…");self.status.setWordWrap(True);layout.addWidget(self.status)
        self.clock=QLabel();layout.addWidget(self.clock)
        self.bar=QProgressBar();self.bar.setRange(0,0);layout.addWidget(self.bar)
        self.button=QPushButton("Cancel");layout.addWidget(self.button);self.button.clicked.connect(self.reject)
        self.start=time.monotonic()
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll)
    def work(self):
        try: self.result=self.task(lambda *args:self.events.put(args),self.flag.is_set)
        except Exception as exc: self.error=str(exc)
        finally:self.events.put(None)
    def execute(self):
        self.thread=threading.Thread(target=self.work,daemon=False)
        self.thread.start();self.timer.start(100);self.exec();self.thread.join();return self.result
    def poll(self):
        self.clock.setText(f"Elapsed: {time.monotonic()-self.start:.1f} s")
        while True:
            try:item=self.events.get_nowait()
            except queue.Empty:return
            if item is None:
                self._worker_finished=True;self.timer.stop();self.accept();return
            msg,value,total=item
            if not self.flag.is_set(): self.status.setText(msg)
            self.bar.setRange(0,total if total>0 else 0)
            if total>0:self.bar.setValue(value)
    def reject(self):
        if self._worker_finished:super().reject()
        else:
            self.flag.set();self.button.setEnabled(False);self.status.setText("Cancel requested. Waiting for the current backend job to stop.")
    def closeEvent(self,event):
        if self._worker_finished:event.accept()
        else:self.reject();event.ignore()
