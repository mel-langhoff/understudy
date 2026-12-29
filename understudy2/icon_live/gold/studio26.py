"""Expose the background editor directly in the Studio import rail and menu."""
from pathlib import Path
from PIL import ImageOps
from PySide6.QtWidgets import QMessageBox,QDialog
from ..core import prepared_photo
from .mask25 import source_hash,composite

def session_mask(studio,source):
    selected=getattr(studio,"_icon_mask26",None)
    if selected is not None and selected.source_sha==source_hash(source) and selected.size==source.size:
        return selected
    return None

def restore(host):
    selected=session_mask(host.studio,host.source)
    if selected is None:return
    host.manual_mask25=selected
    host.mask_auto25=host.isolate.isChecked()
    host.isolate.setChecked(True)
    host.crop_cache24=None
    from .mask25_ui import sync
    sync(host)
    photo,_,_=composite(host.source,selected,selected.sha)
    host.left.set_image(ImageOps.contain(photo,(1000,1000)))
    host.status.setText("Edited background from Studio loaded. Select subject and preview crop before generating.")

def edit(studio):
    from .dialog import ROOT
    from .mask25_ui import Editor
    from .layout26 import scroll_dialog
    try:
        source=prepared_photo(studio)
        if source is None:raise ValueError("Open a photograph in Studio first.")
        editor=Editor(studio,ROOT,source,session_mask(studio,source))
        editor.use.setText("Keep mask for Icon Gold")
        editor.use.setToolTip("Use this mask when opening Icon Gold for the same photo. Does not change your Studio artwork.")
        scroll_dialog(editor)
        if editor.exec()==QDialog.DialogCode.Accepted:
            studio._icon_mask26=editor.selected
            QMessageBox.information(studio,"Background ready","The edited mask is ready for this photograph. Open Create stencil · Icon to use it, or use Save cutout PNG in the editor to export it.")
        editor.deleteLater()
    except Exception as exc:QMessageBox.warning(studio,"Edge finder",str(exc))

def attach(studio,import_layout,button):
    entry=button("Edge finder / edit background…",lambda:edit(studio))
    entry.setToolTip("Highlight rough edges, refine the mask or save a cutout without starting the AI generator.")
    import_layout.addWidget(entry)
    from PySide6.QtCore import QTimer
    QTimer.singleShot(0,lambda:attach_menu(studio))


def attach_menu(studio):
    window=studio.window()
    if not callable(getattr(window,"menuBar",None)):return
    bar=window.menuBar()
    if getattr(studio,"_icon_edge_menu26",None) is not None:return
    menu=bar.addMenu("Photo tools")
    action=menu.addAction("Edge finder / edit background…")
    action.triggered.connect(lambda:edit(studio))
    studio._icon_edge_menu26=menu
