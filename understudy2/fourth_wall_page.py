"""Fourth Wall lives inside Understudy's existing stacked navigation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QPushButton,QMessageBox

class FourthWallPage(QWidget):
    def __init__(self):
        super().__init__()
        self.stage=None;self.pending=None
        self.layout_box=QVBoxLayout(self);self.layout_box.setContentsMargins(0,0,0,0)
        self.loading=QLabel("Opening Fourth Wall…");self.loading.setWordWrap(True)
        self.layout_box.addWidget(self.loading)
        self.retry=QPushButton("Retry Fourth Wall");self.retry.hide();self.retry.clicked.connect(self.ensure);self.layout_box.addWidget(self.retry)
        self.setAcceptDrops(True)
    def ensure(self):
        if self.stage is not None:return self.stage
        try:
            from .fourth_wall.app import Studio
            stage=Studio()
            stage.setParent(self,Qt.WindowType.Widget)
            stage.setMinimumSize(0,0)
            self.layout_box.addWidget(stage)
            self.loading.hide();self.retry.hide();self.stage=stage;stage.show()
            return stage
        except Exception as exc:
            self.loading.setText("Fourth Wall could not load: "+str(exc)+". Other Understudy departments are unchanged.")
            self.retry.show();return None
    def showEvent(self,event):
        super().showEvent(event)
        self.ensure()
        if self.pending is not None:QTimer.singleShot(0,self.consume)
    def hideEvent(self,event):
        if self.stage is not None:self.stage.orbit.stop()
        super().hideEvent(event)
    def consume(self):
        if not self.isVisible() or self.pending is None:return
        stage=self.ensure()
        if stage is None:return
        kind,name,image,photo=self.pending;self.pending=None
        if kind=="stencil":stage.separate_stencil(image,name,photo)
        else:
            # Native photo composer reads a file; keep it until the modal closes.
            with TemporaryDirectory(prefix="fourth-wall-photo-") as folder:
                path=Path(folder)/"source.png";image.save(path);stage.photo_to_panes(path=path)
    def add_image(self,name,image,photo=None):
        self.pending=("stencil",name,image.copy(),photo.copy() if photo is not None else None)
        if self.isVisible():QTimer.singleShot(0,self.consume)
    def add_photo(self,name,image):
        self.pending=("photo",name,image.copy(),None)
        if self.isVisible():QTimer.singleShot(0,self.consume)
    def save(self,ask=False):
        stage=self.ensure()
        return stage.save(ask) if stage else False
    def open_file(self):
        stage=self.ensure()
        if stage:stage.open_file()
    def confirm(self):
        return self.stage is None or self.stage.confirm()
