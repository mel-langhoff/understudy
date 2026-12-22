"""Select one source region for every print, leaving the project photo intact."""

from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLabel,
    QRubberBand,
    QDialogButtonBox,
)
from PySide6.QtGui import QPixmap


class Region(QLabel):
    def __init__(self, preview):
        super().__init__()
        self.setPixmap(QPixmap.fromImage(preview))
        self.setFixedSize(preview.size())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.box = QRubberBand(QRubberBand.Shape.Rectangle, self)
        self.box.setGeometry(self.rect())
        self.box.show()

    def mousePressEvent(self, e):
        self.start = e.position().toPoint()

    def mouseMoveEvent(self, e):
        if hasattr(self, "start"):
            area = (
                QRect(self.start, e.position().toPoint())
                .normalized()
                .intersected(self.rect())
            )
            if min(area.width(), area.height()) >= 10:
                self.box.setGeometry(area)

    def mouseReleaseEvent(self, e):
        if hasattr(self, "start"):
            del self.start


def frame(parent, source, convert):
    dlg = QDialog(parent)
    dlg.setWindowTitle("Frame your subject")
    layout = QVBoxLayout(dlg)
    layout.addWidget(
        QLabel("Drag a rectangle around your subject. Your original stays intact.")
    )
    thumb = source.copy()
    thumb.thumbnail((760, 500))
    region = Region(convert(thumb.convert("RGB")))
    layout.addWidget(region, alignment=Qt.AlignmentFlag.AlignCenter)
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    layout.addWidget(buttons)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    r = region.box.geometry()
    sx = source.width / thumb.width
    sy = source.height / thumb.height
    return source.crop(
        (
            int(r.x() * sx),
            int(r.y() * sy),
            max(1, round((r.right() + 1) * sx)),
            max(1, round((r.bottom() + 1) * sy)),
        )
    )
