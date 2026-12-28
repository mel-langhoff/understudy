import sys
from PySide6.QtWidgets import QApplication
from .ui import Workshop
app=QApplication(sys.argv);app.setStyle("Fusion");w=Workshop();w.show();sys.exit(app.exec())
