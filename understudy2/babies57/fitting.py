from PySide6.QtWidgets import QPushButton,QMessageBox
from . import bridge

def designer_class(base):
    class SeparateDesigner(base):
        def __init__(self, owner, home):
            super().__init__(owner, home=home)
            self.setWindowTitle("57 Babies — Fitting Room")
            # The existing Use in Studio command mutates an Understudy project.
            # Here it exports a PNG instead; the user imports it explicitly.
            self.apply.setText("Export for Understudy")
            for widget in self.findChildren(QPushButton):
                if widget.text().strip() == "Wardrobe & quick filters":
                    widget.hide()
            # Do not introduce a new multi-reference route or change its prompts.
        def commit(self):
            if self.output is None:
                return
            try:
                path = bridge.save_export(self.output, self.home)
            except Exception as exc:
                QMessageBox.warning(self, "Export failed", str(exc))
                return
            self.status.setText(f"PNG exported: {path}")
            self.studio.last_export = path
            self.studio.update_export()
            QMessageBox.information(self, "Exported for Understudy",
                                    f"Open this PNG in Understudy:\n{path}")
        def react(self, event):
            events={"started":"working","finished":"done","export_png":"save","approved":"save","failed":"idle","cancelled":"idle"}
            if event in events and hasattr(self.studio,"mascot"):
                self.studio.mascot.play(events[event])
        def open_tools(self):
            # The inherited button is hidden; no unsafe Studio handoff.
            return
    return SeparateDesigner

