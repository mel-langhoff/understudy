"""Small optional animated companion; no effect on model or prompt selection."""
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QSize
from PySide6.QtGui import QMovie
from PySide6.QtWidgets import QLabel
ASSETS=Path(__file__).with_name("assets")
ACTS={
 "Trap Barbie":{"idle":"trap_idle","open":"trap_mirror","working":"sketch","done":"trap_cash","save":"trap_cash","fun":"kiss"},
 "Art Deco":{"idle":"deco_idle","open":"deco_tea","working":"deco_paint","done":"graduate","save":"kiss","fun":"deco_tea"},
 "Cottagecore":{"idle":"cottage_idle","open":"cottage_entrance","working":"cottage_garden","done":"cottage_tea","save":"kiss","fun":"cottage_garden"},
 "Beach Day":{"idle":"beach_idle","open":"beach_bounce","working":"sketch","done":"beach_swim","save":"kiss","fun":"beach_bounce"},
}
class Mascot(QLabel):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(184,154)
        self.setToolTip("Alphonse — click for a little animation")
        self.theme="Trap Barbie";self.motion=True;self.movie_obj=None
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(lambda:self.play("idle"))
    def configure(self,theme,motion=True):
        self.theme=theme;self.motion=bool(motion);self.play("open")
    def play(self,event):
        self.timer.stop()
        if self.movie_obj:
            self.movie_obj.stop()
            self.movie_obj.deleteLater();self.movie_obj=None
        key=ACTS[self.theme].get(event,ACTS[self.theme]["idle"])
        path=ASSETS/(key+".gif")
        if not path.is_file():self.setText("Alphonse");return
        mv=QMovie(str(path));mv.setParent(self);mv.setScaledSize(QSize(154,154))
        self.movie_obj=mv;self.setMovie(mv)
        if self.motion:
            mv.start()
            if event not in ("idle","working"):self.timer.start(4800)
        else:mv.jumpToFrame(0)
    def mousePressEvent(self,event):
        if self.motion:self.play("fun")
        super().mousePressEvent(event)
