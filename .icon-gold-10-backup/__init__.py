"""Icon Specialist — approved 600-step adapter, existing offline FLUX.3 backend."""
def show(studio):
    from PySide6.QtWidgets import QMessageBox
    from .core import prepared_photo
    try:
        source=prepared_photo(studio)
        if source is None:raise ValueError("Open a photograph in Studio first.")
        from .gold.dialog import IconDialog
        dialog=IconDialog(studio,source);dialog.exec();dialog.deleteLater()
    except Exception as exc:
        QMessageBox.warning(studio,"Icon Specialist",str(exc))
