"""Icon Specialist — approved 600-step adapter, existing offline FLUX.3 backend."""
def show(studio):
    from PySide6.QtWidgets import QMessageBox
    from .core import prepared_photo
    try:
        source=prepared_photo(studio)
        if source is None:raise ValueError("Open a photograph in Studio first.")
        from .gold.ui10 import IconDialog
        dialog=IconDialog(studio,source)
        try:
            from ..director28.ui import attach_gold
            attach_gold(dialog)
        except Exception as exc:
            QMessageBox.warning(studio,"Alphonse chat unavailable",str(exc))
        try:
            from ..artist28.ui import attach
            attach(dialog)
        except Exception as exc:
            QMessageBox.warning(studio,"Interactive Artist unavailable",str(exc))
        dialog.exec();dialog.deleteLater()
    except Exception as exc:
        QMessageBox.warning(studio,"Icon Specialist",str(exc))
