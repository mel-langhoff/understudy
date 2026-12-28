"""Theatrical startup animation; never simulates generation progress."""
from PySide6.QtCore import Qt,QSize,QTimer
from PySide6.QtGui import QMovie,QPixmap
from PySide6.QtWidgets import QDialog,QFrame,QLabel,QVBoxLayout,QProgressBar,QPushButton
from .atelier_style import ASSETS
from .appearance import is_foreman
from .atelier_pet import PetState

def build_splash(splash,preview=False):
    from .atelier_beach import is_beach,build_beach_splash
    from .atelier_cottage import is_cottage
    from .atelier_cinema import entrance_available,build_entrance
    if is_cottage() and entrance_available("cottage"):return build_entrance(splash,"cottage",preview)
    if is_beach() and entrance_available("beach"):return build_entrance(splash,"beach",preview)
    if is_beach():return build_beach_splash(splash,preview)
    pink=is_foreman()
    motion=PetState().flag('motion')
    if pink:splash.setFixedSize(650,565)
    else:splash.setFixedSize(690,605)
    lay=QVBoxLayout(splash);lay.setContentsMargins(10,10,10,10)
    card=QFrame();card.setObjectName("atelierCard");box=QVBoxLayout(card);box.setContentsMargins(16,10,16,10)
    lay.addWidget(card)
    title=QLabel("Understudy");title.setObjectName("atelierTitle");title.setAlignment(Qt.AlignmentFlag.AlignCenter);box.addWidget(title)
    art=QLabel();art.setAlignment(Qt.AlignmentFlag.AlignCenter);art.setMinimumHeight(405 if pink else 435);box.addWidget(art,1)
    if not pink:art.setObjectName("atelierEntranceArt")
    if is_foreman():
        movie=QMovie(str(ASSETS/"escalade.gif"))
        if motion and movie.isValid():
            movie.setScaledSize(QSize(410,410));art.setMovie(movie);splash._atelier_movie=movie;movie.start()
        else:art.setPixmap(QPixmap(str(ASSETS/"escalade.png")).scaled(410,410,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    else:
        movie=QMovie(str(ASSETS/"alphonse_camera_wave.gif"))
        if motion and movie.isValid():
            movie.setScaledSize(QSize(420,420));art.setMovie(movie)
            splash._atelier_camera_movie=movie;movie.start()
        else:
            art.setPixmap(QPixmap(str(ASSETS/"classic.png")).scaled(410,410,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    caption=QLabel("Places, darling! Alphonse is pulling up." if is_foreman() else "Places, darling. The curtain is rising.")
    caption.setAlignment(Qt.AlignmentFlag.AlignCenter);box.addWidget(caption)
    splash.grill=QProgressBar();splash.grill.setRange(0,0 if not preview else 100)
    if preview:splash.grill.setValue(100)
    splash.grill.setTextVisible(False);box.addWidget(splash.grill)
    splash._atelier_skip=QPushButton("Close preview" if preview else "Open workspace")
    splash._atelier_skip.setEnabled(preview);box.addWidget(splash._atelier_skip,0,Qt.AlignmentFlag.AlignHCenter)

def stop_movie(splash):
    if hasattr(splash,"_atelier_movie"):splash._atelier_movie.stop()
    if hasattr(splash,"_atelier_camera_movie"):splash._atelier_camera_movie.stop()

def preview_entrance(parent):
    d=QDialog(parent);d.setWindowTitle("Entrance preview")
    build_splash(d,True);d._atelier_skip.clicked.connect(d.accept)
    try:d.exec()
    finally:stop_movie(d)

def launch_splash(app,Splash,Window):
    splash=Splash();splash.show();app.processEvents()
    window=Window()
    splash.grill.setRange(0,100);splash.grill.setValue(100)
    splash._atelier_skip.setEnabled(True)
    shown=False
    def finish():
        nonlocal shown
        if shown:return
        shown=True;stop_movie(splash);window.show();splash.close()
    splash._atelier_skip.clicked.connect(finish)
    if hasattr(splash,"_atelier_camera_movie"):
        # Once the real window is ready, let the greeting play once. Open workspace
        # remains enabled so the user can skip without waiting.
        movie=splash._atelier_camera_movie
        movie.stop();movie.jumpToFrame(0);movie.start()
        delay=2560
    else:delay=1250 if is_foreman() and PetState().flag('motion') else 250
    if getattr(splash,"_beach_entrance",False):delay=1600 if PetState().flag("motion") else 250
    if getattr(splash,"_cinema_entrance",False):
        art=getattr(splash,"_cinema_art",None)
        delay=1600 if art is not None and art.motion else 250
        # Once startup is complete, give the optional gardening movie one play.
        # Open workspace is already enabled; this delay is always skippable.
        if getattr(splash,"_cinema_theme",None)=="cottage" and art is not None and art.motion and art.clip:
            import time
            art.start=time.monotonic()
            art.update()
            delay=min(3200,round(art.clip.total*1000))
    QTimer.singleShot(delay,finish)
    return app.exec()
