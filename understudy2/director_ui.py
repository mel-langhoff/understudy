import json
from dataclasses import asdict
from pathlib import Path
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPlainTextEdit, QPushButton, QFileDialog, QMessageBox, QCheckBox

def open_report(window):
    try:
        from backstage.dean.evaluator import StencilEvaluator
        from backstage.dean.policy import QualityPolicy
        from backstage.director.verdict import assess
        dialog = QDialog(window)
        dialog.setWindowTitle('The Director â€” Every masterpiece needs direction.')
        dialog.resize(650, 500)
        layout = QVBoxLayout(dialog)
        verdict = QLabel('The Director awaits your performance.')
        verdict.setStyleSheet('font-size: 22px; font-weight: bold;')
        layout.addWidget(verdict)
        note = QLabel('Technical stencil checks only. Likeness and artistic quality require human review.')
        note.setWordWrap(True); layout.addWidget(note)
        anomaly = QCheckBox('Flag unusual artistic choice (manual review)'); layout.addWidget(anomaly)
        details = QPlainTextEdit(); details.setReadOnly(True); layout.addWidget(details)
        data = {}
        def refresh():
            if not data: return
            score, result = assess(data['metrics'], data.get('warnings', []), anomaly.isChecked())
            verdict.setText(str(result))
            details.setPlainText(json.dumps({'technical_score': score, **data}, indent=2))
        def active():
            studio = window.current()
            image = getattr(studio, 'preview', None)
            if image is None:
                QMessageBox.information(dialog, 'The Director', 'Generate or import a stencil first.'); return
            report = StencilEvaluator().evaluate(image)
            data.clear(); data.update(metrics=asdict(report), warnings=QualityPolicy().inspect(report)); refresh()
        def load():
            path, _ = QFileDialog.getOpenFileName(dialog, 'Open evaluation report', '', 'JSON reports (*.json)')
            if path:
                try:
                    candidate = json.loads(Path(path).read_text(encoding='utf-8'))
                    assess(candidate['metrics'], candidate.get('warnings', []))
                    data.clear(); data.update(candidate); refresh()
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    QMessageBox.warning(dialog, 'The Director', str(exc))
        for label, callback in [('Evaluate current stencil', active), ('Open saved report', load)]:
            b = QPushButton(label); b.clicked.connect(callback); layout.addWidget(b)
        anomaly.toggled.connect(refresh)
        if getattr(window.current(), 'preview', None) is not None: active()
        dialog.exec()
    except Exception as exc:
        QMessageBox.warning(window, 'The Director', str(exc))
