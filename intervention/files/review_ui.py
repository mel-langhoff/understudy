from pathlib import Path
from PIL import Image, ImageOps
from PySide6.QtCore import Qt, QEventLoop, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QCheckBox,
    QPlainTextEdit,
    QFileDialog,
    QMessageBox,
    QApplication,
)
from .gallery import qt
from .takes import read
from . import rehearsal as lab
from .guard import archived_report

SUBJECTS = [
    "General",
    "Single portrait",
    "Two people",
    "Group",
    "Animal",
    "Landscape",
    "Object",
]
PROMPTS = [
    "",
    "Preserve the exact face outline, gaze, mouth shape, visible teeth and silhouette of the hair. Keep the chin distinct from the neck.",
    "Exactly two people. Maintain each individual smile, visible teeth, hairline, age, clothing and position. Preserve the point where the faces touch if present. Trace each arm from its own shoulder to its own hand. Preserve the embrace and occlusions if present. Keep ornaments outside both silhouettes.",
    "Retain the exact number and order of people. Preserve individual features, expressions, clothing and the ownership of overlapping arms and hands.",
    "Match the species, muzzle length, ear shape, coat markings and head angle.",
    "Keep the horizon, perspective, tree groups, skyline and relative scale. No added figures.",
    "Preserve object count, mechanical connections, perspective and proportions.",
]
REASONS = [
    "",
    "Likeness changed",
    "Hands or pose",
    "Clothes or props",
    "Copied photo",
    "Copied reference",
    "Too dark",
    "Too faint",
    "Wrong style",
    "Background",
    "Other",
]
FIX = [
    "",
    "Restore the source eyes, smile, teeth, cheek shape and jaw. Keep the same age and expression.",
    "Trace the original arms to their hands and restore the exact overlap and gesture.",
    "Restore the original clothing shapes and accessories. Remove invented objects.",
    "Redraw all surfaces in the selected medium, including the face.",
    "Remove every subject or prop borrowed from the style example. Restore the original photograph’s composition and distinctive features.",
    "Open the shadows with broad white gaps and keep the jaw separate.",
    "Reinforce the silhouette and key feature contours.",
    "Carry the medium through the subject, including skin and clothing.",
    "Remove distracting scenery while retaining the subject outline.",
    "",
]


def swatches(im):
    im = im.convert("RGB").resize((384, 384))
    board = Image.new("RGB", (384, 384))
    for i, (x, y) in enumerate([(0, 0), (256, 0), (0, 256), (256, 256)]):
        board.paste(
            im.crop((x, y, x + 128, y + 128)).resize((192, 192)),
            (i % 2 * 192, i // 2 * 192),
        )
    return board


def action(layout, text, callback):
    b = QPushButton(text)
    b.setAutoDefault(False)

    def safe():
        try:
            callback()
        except Exception as exc:
            QMessageBox.warning(b, "Rehearsal", str(exc))

    b.clicked.connect(safe)
    layout.addWidget(b)
    return b


def row(layout):
    r = QHBoxLayout()
    layout.addLayout(r)
    return r


def combo(layout, items, value):
    w = QComboBox()
    w.addItems(items)
    w.setCurrentText(value)
    layout.addWidget(w)
    return w


def line(layout, text):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(True)
    layout.addWidget(w)
    return w


def review_take(studio):
    path, data = studio.history[studio.view.currentIndex() - 2]
    src = read(path / "source.png")
    art = read(path / "art.png")
    report = lab.analyze(src, art, data["mode"])
    prior = lab.load(path / "review.json", {})
    check = archived_report(path, data, src, art, read(path / "raw.png"))
    d = QDialog(studio)
    d.setWindowTitle("The Director   /   Review take")
    d.resize(770, min(660, studio.screen().availableGeometry().height() - 60))
    col = QVBoxLayout(d)
    pics = row(col)

    class Detail(QLabel):
        def mousePressEvent(self, event):
            if self.zoomed:
                zoom()
                return
            pic = self.pixmap()
            x = (event.position().x() - (self.width() - pic.width()) / 2) / pic.width()
            y = (
                event.position().y() - (self.height() - pic.height()) / 2
            ) / pic.height()
            if 0 <= x <= 1 and 0 <= y <= 1:
                zoom(x, y)

    panels = []
    for im in (src, art):
        pic = Detail()
        pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pic.setCursor(Qt.CursorShape.CrossCursor)
        pics.addWidget(pic)
        panels.append((pic, im))

    def zoom(x=None, y=None):
        for pic, im in panels:
            pic.zoomed = x is not None
            tile = im
            if x is not None:
                w, h = im.size
                x0 = max(0, min(w - w // 3, round(x * w - w / 6)))
                y0 = max(0, min(h - h // 3, round(y * h - h / 6)))
                tile = im.crop((x0, y0, x0 + max(1, w // 3), y0 + max(1, h // 3)))
            pic.setPixmap(QPixmap.fromImage(qt(ImageOps.contain(tile, (335, 195)))))

        reset.setText(
            "Reset both views"
            if x is not None
            else "Click either picture to inspect the same area in both"
        )

    reset = action(col, "Compare", lambda: zoom())
    zoom()
    line(
        col,
        f"Dark pixels {report['ink']:.1%}    •    Edge density {report['edge']:.1%}    •    Tone change {report['tone_change']:.1%}",
    )
    line(
        col,
        " ".join(report["issues"])
        or "No technical flags. Check likeness, hands, style and background by eye.",
    )
    if check["flags"]:
        line(col, "Reference / structure checks: " + " ".join(check["flags"]))
    if check["blocked"] or data.get("stage") == "draft":
        line(
            col,
            "Training approval unavailable for this take. Keep it for review or refine it.",
        )
    line(
        col,
        "Coarse image comparison only. Inspect subjects, hands, likeness and props yourself.",
    )
    line(
        col,
        "Decision                                    Subject                                    Main issue",
    )
    choices = row(col)
    decisions = ["Unreviewed", "Approved", "Rework", "Rejected"]
    if check["blocked"] or data.get("stage") == "draft":
        decisions.remove("Approved")
    decision = combo(
        choices,
        decisions,
        prior.get("decision", "Unreviewed"),
    )
    category = combo(
        choices, SUBJECTS, prior.get("category", data.get("subject", "General"))
    )
    issue = combo(choices, REASONS, prior.get("reason", ""))
    note = QPlainTextEdit()
    note.setFixedHeight(70)
    note.setPlaceholderText(
        "What should change? Choose an issue for a suggested correction."
    )
    note.setPlainText(prior.get("note", ""))
    col.addWidget(note)

    def suggest(i):
        if not note.toPlainText().strip() or note.toPlainText() in FIX:
            note.setPlainText(FIX[i])

    issue.currentIndexChanged.connect(suggest)
    bench = QCheckBox("Reserve this entire photo for benchmarking")
    bench.setChecked(lab.load(path.parent / "split.json", {}).get("benchmark", False))
    col.addWidget(bench)
    confirmed = QCheckBox(
        "I checked subject count, likeness, pose, props and style against the source"
    )
    confirmed.setChecked(prior.get("decision") == "Approved")
    col.addWidget(confirmed)
    line(
        col,
        "Approved examples become eligible for local training and export. Feedback stays on this computer.",
    )

    def save(refine=False):
        text = note.toPlainText().strip()
        if refine and not text:
            raise ValueError("Enter a correction first.")
        choice = "Rework" if refine else decision.currentText()
        if choice == "Approved" and not confirmed.isChecked():
            raise ValueError("Confirm the visual comparison before approval.")
        lab.review(
            path,
            choice,
            category.currentText(),
            issue.currentText(),
            text,
            bench.isChecked(),
        )
        studio.status.setText("Review saved • " + choice)
        d.accept()
        if refine:
            studio.refine_take(text, category.currentText())

    bottom = row(col)
    action(bottom, "Save review", save)
    action(bottom, "Save as rework + refine", lambda: save(True))
    action(bottom, "Cancel", d.reject)
    d.exec()


def work(parent, task):
    from concurrent.futures import ThreadPoolExecutor
    from PySide6.QtWidgets import QProgressDialog

    wait = QProgressDialog("Working locally…", "", 0, 0, parent)
    wait.setCancelButton(None)
    wait.setWindowFlags(
        Qt.WindowType.Dialog
        | Qt.WindowType.CustomizeWindowHint
        | Qt.WindowType.WindowTitleHint
    )
    wait.setWindowModality(Qt.WindowModality.ApplicationModal)
    wait.setMinimumDuration(0)
    loop = QEventLoop()
    timer = QTimer(wait)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(task)
        timer.timeout.connect(lambda: loop.quit() if future.done() else None)
        timer.start(60)
        wait.show()
        loop.exec()
        timer.stop()
        wait.close()
        return future.result()


def workshop(studio):
    d = QDialog(studio)
    d.setWindowTitle("Rehearsal   /   Local training")
    d.resize(665, 460)
    layout = QVBoxLayout(d)
    summary = line(layout, "")
    modelpath = studio.home / "ink-candidate.json"

    def reload():
        rows, stats = work(studio, lambda: lab.collect(studio.home))
        train = [r for r in rows if r["split"] == "train"]
        summary.setText(
            f"{len(rows)} approved and unique    •    {len(train)} training    •    {len(rows)-len(train)} benchmark\n{stats['rework']} rework    •    {stats['rejected']} rejected    •    {stats['duplicates']} duplicates    •    {stats['skipped']} unreadable"
        )

    reload()
    line(
        layout,
        "Train an ink model from reviewed stencils. Use at least two training photos and a different benchmark photo. Adjust ink locally or import corrected artwork before approving. The model learns which pixels to cut from raw artwork.",
    )
    score = line(layout, "")

    def show_model():
        m = lab.load(modelpath)
        if not m:
            score.setText("No trained ink candidate yet.")
            return
        score.setText(
            f"Last run • {m['examples']} training takes · {m['benchmark']} benchmark takes\nBlack-pixel overlap with approved benchmarks    Default {m['baseline']:.1%}    Learned {m['learned']:.1%}\n"
            + (
                "No improvement. Keep the default."
                if m["learned"] <= m["baseline"]
                else "Higher overlap on this sample. Check the details before adopting."
            )
        )

    show_model()

    def train():
        work(d, lambda: lab.train(studio.home))
        show_model()

    def apply():
        m = lab.load(modelpath)
        if not m:
            raise ValueError("Train an ink candidate first.")
        path, data = studio.history[studio.view.currentIndex() - 2]
        pred = lab.predict(read(path / "raw.png"), m)
        if pred.getcolors(1):
            raise ValueError(
                "The candidate produced a blank result. Try Adjust ink locally."
            )
        studio.add_local(pred, "Learned ink", "Stencil", m["created"])
        d.accept()

    def export():
        dest, _ = QFileDialog.getSaveFileName(
            d,
            "Export approved images, guides, prompts and review notes",
            "Rehearsal.zip",
            "ZIP (*.zip)",
        )
        if dest:
            count = work(d, lambda: lab.export(studio.home, dest))
            QMessageBox.information(
                d, "Rehearsal", f"Exported {count} reviewed pairs to {dest}"
            )

    buttons = row(layout)
    action(buttons, "Train ink candidate", train)
    action(buttons, "Try on selected take", apply).setEnabled(studio.output is not None)
    line(
        layout,
        "Export includes all approved training and benchmark images, style guides, prompts and review notes. Keep this ZIP private.",
    )
    action(layout, "Export approved dataset…", export)
    action(layout, "Close", d.accept)
    d.exec()
