"""Local subject-guided generation experiments for Understudy."""
import json
import uuid
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QImage, QPixmap, QPainter, QPen, QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QPushButton, QCheckBox, QMessageBox, QDialogButtonBox, QWidget, QSpinBox,
    QScrollArea)

GUIDES = {
    "Portrait": "Draw the visible eyelids, pupils and small eye highlights. Keep the original nose width, mouth corners and expression. Trace the cheeks into a continuous lower jaw. Separate the chin from the neck and clothing with a narrow strip of white. Keep the entire visible outline of headwear and glasses.",
    "Group portrait": "Keep every person in the same position and at the same scale. Draw each face individually with distinct eyes, mouth, cheek and jaw contours. Preserve ages, expressions and overlaps.",
    "Animal": "Keep the animal's exact markings, ears, muzzle, nose shape and eye highlights. Use tapered groups of fur strokes along the silhouette. Separate the lower jaw from the chest.",
    "Object": "Retain exact proportions, perspective, openings and mechanical connections. Use continuous outlines and simplify reflections into small flat shapes.",
    "Landscape": "Keep the horizon, silhouettes and spatial relationships. Separate near and far forms with varied line weights. Group foliage into readable masses."
}


def prompt(subject, notes):
    return ("Redraw image one as a single hand-engraving stencil in pure black ink on blank white paper. "
            "Keep the same subject count, likeness, pose, proportions and framing. " + GUIDES[subject] +
            " Use a strong outer contour and finer internal lines. Leave lit planes white. Replace photographic shading with a few hard-edged black shapes. "
            "Omit scenery behind the subject, gray tones, hatching, texture noise and new accessories. "
            "Any later images guide stroke style only. " + notes.strip()).strip()


def lift(photo, region, strength):
    if not region or not strength:
        return photo.copy()
    im = photo.convert("RGB")
    x,y,r,b = region
    mask = Image.new("L", im.size)
    ImageDraw.Draw(mask).ellipse((x,y,r-1,b-1),fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(max(1,min(r-x,b-y)*.09)))
    lut = [round(255*(i/255)**(1-strength/125)) for i in range(256)]
    return Image.composite(im.point(lut*3),im,mask)


def critique(image):
    h = image.convert("L").histogram()
    n = sum(h)
    ink = sum(h[:128])*100/n
    mid = sum(h[25:231])*100/n
    warnings = []
    if ink < 1 or ink > 85:
        warnings.append("Check ink coverage")
    if mid > 12:
        warnings.append("Check gray shading")
    return f"{ink:.1f}% dark · {mid:.1f}% midtones" + ("\n"+" · ".join(warnings) if warnings else "")


def pix(im):
    im = im.convert("RGB")
    return QPixmap.fromImage(QImage(im.tobytes(),*im.size,im.width*3,QImage.Format.Format_RGB888).copy())


class Focus(QWidget):
    def __init__(self, photo):
        super().__init__()
        self.photo = photo
        self.small = photo.copy()
        self.small.thumbnail((760,600))
        self.original = pix(self.small)
        self.rendered = self.original
        self.region = self.start = None
        self.strength = 32
        self.setMinimumSize(250,185)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def area(self):
        size = self.original.size().scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio)
        rect = QRect(self.rect().topLeft(),size)
        rect.moveCenter(self.rect().center())
        return rect

    def coords(self, e):
        a = self.area()
        return tuple(max(0,min(n,round((p-z)*n/d))) for p,z,n,d in (
            (e.position().x(),a.x(),self.photo.width,a.width()),
            (e.position().y(),a.y(),self.photo.height,a.height())))

    def mousePressEvent(self,e):
        if self.area().contains(e.position().toPoint()):
            self.start = self.coords(e)
            self.region = None
            self.rendered = self.original
            self.update()

    def mouseMoveEvent(self,e):
        if self.start is None:
            return
        x,y = self.start
        u,v = self.coords(e)
        self.region = (min(x,u),min(y,v),max(x,u),max(y,v)) if abs(x-u)>3 and abs(y-v)>3 else None
        self.update()

    def mouseReleaseEvent(self,e):
        self.mouseMoveEvent(e)
        self.start = None
        self.refresh(self.strength)

    def refresh(self, value):
        self.strength = value
        if self.region:
            sx,sy = self.small.width/self.photo.width,self.small.height/self.photo.height
            box = [round(p*s) for p,s in zip(self.region,(sx,sy,sx,sy))]
            box[2] = max(box[0]+1,box[2])
            box[3] = max(box[1]+1,box[3])
            self.rendered = pix(lift(self.small,box,value))
        else:
            self.rendered = self.original
        self.update()

    def paintEvent(self,e):
        p = QPainter(self)
        p.fillRect(self.rect(),QColor("#10131a"))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        a = self.area()
        p.drawPixmap(a,self.rendered)
        if self.region:
            x,y,r,b = self.region
            sx,sy = a.width()/self.photo.width,a.height()/self.photo.height
            rect = QRect(a.x()+round(x*sx),a.y()+round(y*sy),round((r-x)*sx),round((b-y)*sy))
            for color,width in [("#101010",4),("#ffd266",2)]:
                p.setPen(QPen(QColor(color),width))
                p.drawEllipse(rect)
        p.end()


def setup(dialog, layout, photo):
    dialog.resize(860,565)
    dialog.subject = QComboBox()
    dialog.subject.addItems(["Classic",*GUIDES])
    layout.addWidget(QLabel("Subject"))
    layout.addWidget(dialog.subject)
    dialog.trial = QComboBox()
    dialog.trial.addItems(["Guided only · 1 job","Classic + guided · 2 jobs","Classic + guided + shadow lift · 3 jobs"])
    layout.addWidget(dialog.trial)
    panel = QWidget()
    side = QVBoxLayout(panel)
    side.addWidget(QLabel("Drag around the face or shadow to lighten"))
    dialog.focus = Focus(photo)
    side.addWidget(dialog.focus,1)
    dialog.amount = QSpinBox()
    dialog.amount.setRange(0,65)
    dialog.amount.setValue(32)
    dialog.amount.setPrefix("Shadow lift  ")
    dialog.amount.setSuffix("%")
    dialog.amount.valueChanged.connect(dialog.focus.refresh)
    side.addWidget(dialog.amount)
    reset = QPushButton("Clear selection")
    def clear():
        dialog.focus.region = None
        dialog.focus.refresh(dialog.amount.value())
    reset.clicked.connect(clear)
    side.addWidget(reset)
    tip = QLabel("The oval is a guide. Only the lifted version uses it. All comparisons run sequentially.")
    tip.setWordWrap(True)
    side.addWidget(tip)
    dialog.layout().addWidget(panel,1)
    def changed():
        active = dialog.subject.currentIndex()>0
        dialog.trial.setVisible(active)
        panel.setVisible(active)
        dialog.resize(860 if active else 510,565)
    dialog.subject.currentIndexChanged.connect(changed)
    changed()


def plan(dialog, photo):
    request = dialog.request()
    if not dialog.subject.currentIndex():
        return [("Classic",photo,request)]
    subject = dialog.subject.currentText()
    guided = dict(request, guided_text=prompt(subject,request["instructions"]),subject=subject)
    count = dialog.trial.currentIndex()+1
    region = dialog.focus.region
    amount = dialog.amount.value()
    base = ("Classic",photo,request)
    plain = ("Guided",photo,guided)
    if count == 3 and not (region and amount):
        raise ValueError("Drag around the face and choose a lift above zero for the third version.")
    if region and amount:
        enhanced = ("Guided + lift",lift(photo,region,amount),dict(guided,region=region,lift=amount))
    else:
        enhanced = plain
    return [[enhanced],[base,enhanced],[base,plain,enhanced]][count-1]


def save_pair(photo, chosen, root=None):
    root = Path(root or Path.home()/".understudy"/"approved")
    folder = root/uuid.uuid4().hex
    folder.mkdir(parents=True)
    title,source,settings,result,refs = chosen
    photo.save(folder/"source.png")
    if "region" in settings:
        source.save(folder/"lifted.png")
    result.save(folder/"approved.png")
    meta = dict(settings,variant=title,critique=critique(result),reference_names=refs)
    meta.pop("references",None)
    (folder/"settings.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
    return folder


class Review(QDialog):
    def __init__(self,parent,photo,results):
        super().__init__(parent)
        self.resize(1080,640)
        self.setWindowTitle("Choose a stencil")
        self.index = None
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        holder = QWidget()
        row = QHBoxLayout(holder)
        scroll.setWidget(holder)
        layout.addWidget(scroll,1)
        for i,(name,im) in enumerate([("Source",photo)]+[(v[0],v[3]) for v in results]):
            col = QVBoxLayout()
            row.addLayout(col,1)
            col.addWidget(QLabel(name))
            small = im.copy()
            small.thumbnail((285,385))
            view = QLabel()
            view.setAlignment(Qt.AlignmentFlag.AlignCenter)
            view.setPixmap(pix(small))
            col.addWidget(view,1)
            if i:
                col.addWidget(QLabel(critique(im)))
                choose = QPushButton("Use this stencil")
                choose.clicked.connect(lambda checked=False,j=i-1:self.pick(j))
                col.addWidget(choose)
            zoom = QPushButton("Inspect full size")
            zoom.clicked.connect(lambda checked=False,image=im:self.inspect(image))
            col.addWidget(zoom)
        layout.addWidget(QLabel("The Director measures tones. Check eyes, chin and likeness yourself."))
        self.save = QCheckBox("Save chosen photo and stencil as an approved example on this computer")
        layout.addWidget(self.save)
        cancel = QPushButton("Keep current stencil")
        cancel.clicked.connect(self.reject)
        layout.addWidget(cancel)

    def inspect(self, image):
        d = QDialog(self)
        d.setWindowTitle("Full size")
        d.resize(820,610)
        box = QVBoxLayout(d)
        scroll = QScrollArea()
        label = QLabel()
        label.setPixmap(pix(image))
        scroll.setWidget(label)
        box.addWidget(scroll)
        d.exec()
        d.deleteLater()

    def pick(self,i):
        self.index = i
        self.accept()


def generate(studio, options, job_class):
    photo = options.photo
    runs = plan(options,photo)
    results = []
    for i,(title,source,request) in enumerate(runs,1):
        request = request.copy()
        if results:
            request.update(mode="manual" if paths else "none",references=paths,fixed_seed=seed)
        job = job_class(studio,source,request)
        job.setWindowTitle(f"{i} / {len(runs)}   ·   {title}")
        try:
            if job.exec()!=QDialog.DialogCode.Accepted or job.result_image is None:
                if job.failure:
                    studio.message(job.failure)
                break
            paths,seed = job.selected_paths,job.sampler_seed
            request["actual_seed"] = seed
            results.append((title,source,request,job.result_image,job.reference_names))
        finally:
            job.deleteLater()
    if not results:
        return
    chosen = results[0]
    if options.subject.currentIndex():
        review = Review(studio,photo,results)
        try:
            if review.exec()!=QDialog.DialogCode.Accepted or review.index is None:
                return
            chosen = results[review.index]
            if review.save.isChecked():
                try:
                    folder = save_pair(photo,chosen)
                    studio.message(f"Approved example saved in {folder}")
                except OSError as exc:
                    studio.message(f"Could not save approved example: {exc}")
        finally:
            review.deleteLater()
    from .tutor_engine import identity
    studio.tutor_source = identity(photo)
    studio.tutor_attempt = chosen[3]
    studio.project.change(chosen[3])
    studio.dirty = True
    studio.reset_controls()
    studio.sync()
