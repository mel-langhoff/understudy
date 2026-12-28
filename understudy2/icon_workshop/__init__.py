"""Icon Workshop and Toolroom — no model loading or training."""
def show(studio=None):
    from .ui import Workshop
    from PySide6.QtWidgets import QMessageBox
    try:
        dialog=Workshop(studio)
        dialog.exec()
    except Exception as exc:
        QMessageBox.warning(studio,"Icon Workshop",str(exc))
