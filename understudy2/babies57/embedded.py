"""Entry via the existing Understudy Costume Department button."""
def prepared_photo(studio):
    p=studio.project
    if hasattr(p,"generation_photo"):
        photo=p.generation_photo()
    else:
        photo=p.photo
    return photo.convert("RGB") if photo is not None else None

def same_photo(a,b):
    return a is not None and b is not None and a.size==b.size and a.convert("RGB").tobytes()==b.convert("RGB").tobytes()

def apply_to_studio(studio, artwork, source=None):
    # Same explicit commit contract as the recovered Costume 4.1 Designer.
    if source is not None and not same_photo(prepared_photo(studio),source):
        studio.project.set_photo(source.copy())
    studio.project.change(artwork.copy())
    studio.dirty = True
    studio.reset_controls()
    studio.sync()

def open_window(studio, legacy):
    from . import bridge
    from .__main__ import Window
    from PySide6.QtWidgets import QMessageBox
    existing=getattr(studio,"_babies57_window",None)
    if existing is not None:
        existing.raise_();existing.activateWindow();return
    try:
        win=Window(bridge.load_costumes(),restore=False,studio=studio,legacy=legacy)
        studio._babies57_window=win
        win.destroyed.connect(lambda *_:setattr(studio,"_babies57_window",None))
        try:win.import_host_photo()
        except Exception as exc:win.warn("Photograph could not be imported",exc)
        win.show()
    except Exception as exc:
        studio._babies57_window=None
        QMessageBox.warning(studio,"57 Babies could not open",str(exc)+"\nOpening the original Costume Department instead.")
        legacy(studio)
