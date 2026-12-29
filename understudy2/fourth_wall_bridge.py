"""Compatibility route for old toolbar buttons: the embedded page, not a process."""
from PySide6.QtWidgets import QMessageBox
def send_stencil(studio):
    try:
        window=studio.window()
        if getattr(studio,"preview",None) is None:raise ValueError("Create or open a finished stencil first.")
        window.lab.add_image(studio.project.name,studio.preview)
        window.show_page(1)
    except Exception as exc:QMessageBox.warning(studio,"Fourth Wall",str(exc))
