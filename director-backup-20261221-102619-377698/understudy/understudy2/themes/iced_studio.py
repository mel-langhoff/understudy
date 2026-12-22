"""Alternate live Studio layout for the optional George Foreman theme."""
from pathlib import Path
from PIL import Image, ImageOps
from PySide6.QtCore import Qt, QRectF, QPointF, QUrl
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QImage, QLinearGradient, QRadialGradient, QDesktopServices
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QFrame,QLabel,QPushButton,
    QComboBox,QCheckBox,QSlider,QScrollArea,QFileDialog,QMessageBox,QDialog,QPlainTextEdit,QSpinBox,
    QGraphicsDropShadowEffect,QMenu,QApplication,QTabWidget,QSplitter)
from .appearance import is_foreman
from ..backstage_bridge import generate_for_studio
from ..stencil_lab_ui import open_lab
from ..background_eraser import add_eraser_buttons
from ..refine_ui import add_tools

def shadow(w, color="#FF22B2", radius=15):
    effect=QGraphicsDropShadowEffect(w)
    effect.setBlurRadius(radius);effect.setOffset(0);effect.setColor(QColor(color));w.setGraphicsEffect(effect)
    return w

def plaque(text):
    w=QLabel(text);w.setObjectName("plaque");w.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return w

def image_pixmap(image):
    rgba=image.convert('RGBA')
    return QPixmap.fromImage(QImage(rgba.tobytes(),rgba.width,rgba.height,rgba.width*4,QImage.Format.Format_RGBA8888).copy())

class GlassView(QWidget):
    """Visual approximation of illuminated glass, derived from actual working stencil."""
    def __init__(self, stack=False):
        super().__init__()
        self.stack=stack;self.panes=10;self.ink=None;self.color=QColor("#F82E92")
        self.setMinimumSize(145,135)
    def set_image(self,im):
        if im is None:
            self.ink=None
        else:
            mask=ImageOps.invert(im.convert("L"))
            # White paper is clear glass; black ink represents light etching.
            bounds=mask.point(lambda x:255 if x>32 else 0).getbbox()
            if bounds: mask=mask.crop(bounds)
            mask.thumbnail((500,650),Image.Resampling.LANCZOS)
            rgba=Image.new("RGBA",mask.size,(255,235,243,0));rgba.putalpha(mask)
            self.ink=image_pixmap(rgba)
        self.update()
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(),QColor("#0B050D"))
        if self.ink is None:
            p.setPen(QColor("#CDA9C8"));p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,"Import a stencil");return
        n=self.panes if self.stack else 1
        w=min(self.width()*.64,(self.height()-20)*.72);h=min(self.height()-24,w*1.5)
        gap=min(8,(self.width()-w-20)/max(n,1))
        x=(self.width()-w-gap*(n-1))/2;y=(self.height()-h+gap*.33*(n-1))/2
        for i in reversed(range(n)):
            r=QRectF(x+i*gap,y-i*gap*.33,w,h)
            glow=QRadialGradient(r.center(),max(w,h)*.7)
            light=QColor(self.color);light.setAlpha(105 if not i else 45);glow.setColorAt(0,light);glow.setColorAt(1,QColor("#100510"))
            p.setBrush(glow);p.setPen(QPen(self.color,1.5));p.drawRoundedRect(r,5,5)
            p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor("#FFD9F2"),.9));p.drawRoundedRect(r.adjusted(2,2,-2,-2),4,4)
            if i==0:
                scale=min((w-8)/self.ink.width(),(h-8)/self.ink.height())
                iw,ih=self.ink.width()*scale,self.ink.height()*scale
                p.drawPixmap(QRectF(r.center().x()-iw/2,r.center().y()-ih/2,iw,ih),self.ink,QRectF(self.ink.rect()))
            p.setPen(QPen(self.color,3));p.drawLine(r.bottomLeft()+QPointF(4,-2),r.bottomRight()+QPointF(-4,-2))

def build_iced_studio(s, Canvas, panel, label, button):
    outer=QVBoxLayout(s);outer.setContentsMargins(10,9,10,5);outer.setSpacing(8)
    work=QHBoxLayout();work.setSpacing(9);outer.addLayout(work,1)
    tools=panel();left=QVBoxLayout(tools);left.setContentsMargins(12,12,12,12);left.setSpacing(7)
    left.addWidget(plaque("ARTIST TOOLBOX"))
    left.addWidget(button("Open photograph",lambda:s.pick("photo"),accent="violet"))
    left.addWidget(button("Import stencil",lambda:s.pick("stencil"),accent="violet"))
    add_eraser_buttons(s, left, button)
    add_tools(s, left, button)
    left.addWidget(button("Copy photo to editor",s.copy_photo,accent="violet"))
    left.addWidget(label("Dimensions","heading"))
    s.sizebox=QComboBox();s.sizebox.addItems(["4 × 6","6 × 4","8 × 10","8 × 14","14 × 8","10 × 16","16 × 10"]);left.addWidget(s.sizebox)
    gen=QPushButton("GENERATE");gen.setObjectName("primary");gen.setMinimumHeight(48);gen.clicked.connect(lambda:open_lab(s));left.addWidget(gen)
    left.addWidget(button("Quick generation / Portrait Lab",lambda:generate_for_studio(s)))
    info=label("Local Backstage generation");info.setWordWrap(True);left.addWidget(info)
    left.addSpacing(4);left.addWidget(plaque("EDITING"))
    grid=QGridLayout();grid.setSpacing(5)
    for i,(title,action) in enumerate([("Crop",lambda:s.operation("crop")),("Rotate",lambda:s.operation("rotate")),("Mirror",lambda:s.operation("mirror")),("Invert",lambda:s.operation("invert")),("Thicker",lambda:s.operation("bold")),("Thinner",lambda:s.operation("thin")),("Undo",s.undo),("Redo",s.redo),("Fit",s.fit)]):
        b=button(title,action,accent="violet");b.setMinimumHeight(40);grid.addWidget(b,i//3,i%3)
    left.addLayout(grid)
    s.binary=QCheckBox("Two-tone threshold");s.binary.toggled.connect(s.update_preview);s.binary.toggled.connect(s.mark_dirty);left.addWidget(s.binary)
    left.addWidget(button("Apply adjustments",s.apply_preview,True));left.addWidget(button("Reset adjustments",s.reset_controls,accent="violet"))
    left.addStretch()
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);scroll.setFixedWidth(248);scroll.setWidget(tools);work.addWidget(scroll)
    center=QVBoxLayout();center.setSpacing(9);work.addLayout(center,1)
    s.original=Canvas("Drop source photograph");s.result=Canvas("Drop a generated stencil")
    for canvas in (s.original,s.result): canvas.setMinimumSize(135,160)
    split=QSplitter(Qt.Orientation.Horizontal)
    for title,canvas,key in [("ORIGINAL",s.original,"photo"),("STENCIL",s.result,"stencil")]:
        frame=panel();frame.setObjectName("goldFrame")
        layout=QVBoxLayout(frame);layout.setContentsMargins(12,12,12,12);layout.setSpacing(7)
        layout.addWidget(plaque(title),0,Qt.AlignmentFlag.AlignHCenter);layout.addWidget(canvas,1)
        canvas.dropped.connect(lambda path,k=key:s.import_file(k,path))
        split.addWidget(frame)
    split.setSizes([400,400]);center.addWidget(split,1)
    s.sliders={};s.slider_labels={}
    adj=QHBoxLayout();adj.setSpacing(9)
    for controls in [[("Brightness","brightness",30,200,100),("Contrast","contrast",30,230,100)],[("Threshold","threshold",0,255,128)]]:
        frame=panel();box=QVBoxLayout(frame);box.setContentsMargins(12,8,12,8)
        for title,key,mn,mx,val in controls:
            row=QHBoxLayout();row.addWidget(label(title));slider=QSlider(Qt.Orientation.Horizontal);slider.setRange(mn,mx);slider.setValue(val);row.addWidget(slider,1);value=label(str(val));value.setFixedWidth(36);row.addWidget(value);box.addLayout(row)
            s.sliders[key]=slider;s.slider_labels[key]=value
            slider.valueChanged.connect(lambda n,v=value:v.setText(str(n)));slider.valueChanged.connect(s.update_preview);slider.valueChanged.connect(s.mark_dirty)
        if len(controls)==1:
            row=QHBoxLayout();row.addWidget(label("Line thickness"));row.addWidget(button("−",lambda:s.operation("thin")));row.addWidget(button("+",lambda:s.operation("bold")));box.addLayout(row)
        adj.addWidget(frame,1)
    center.addLayout(adj)
    right=QVBoxLayout();right.setSpacing(9);rail=QWidget();rail.setFixedWidth(235);rail.setLayout(right);work.addWidget(rail)
    for title,stack in [("PREVIEW",False),("LAYERS / PANES",True)]:
        frame=panel();v=QVBoxLayout(frame);v.setContentsMargins(12,12,12,10);v.addWidget(plaque(title))
        view=GlassView(stack);v.addWidget(view,1)
        if stack:
            s.iced_stack=view
            count=QSpinBox();count.setRange(1,20);count.setValue(10);count.setSuffix(" panes");v.insertWidget(1,count);count.valueChanged.connect(lambda n:(setattr(view,"panes",n),view.update()))
            v.addWidget(button("Open Layer Lab",lambda: s.window().send_layer(),accent="violet"))
        else:
            s.iced_glass=view
            combo=QComboBox();combo.addItems(["Engraved glass · Ruby","Engraved glass · Amethyst","Engraved glass · Emerald","Engraved glass · Ice"]);v.insertWidget(1,combo)
            combo.currentIndexChanged.connect(lambda i,view=view:(setattr(view,"color",QColor(["#F82E92","#A65AFB","#24E5AA","#86DCFF"][i])),view.update()))
        right.addWidget(frame,1)
    bottom=panel();footer=QHBoxLayout(bottom);footer.setContentsMargins(9,5,9,5)
    s.info=label("");s.info.setWordWrap(True);footer.addWidget(s.info,1)
    for title,fn in [("Save",lambda:s.save()),("Export PNG",s.export_png),("Export PDF",s.export_pdf),("Print",lambda:print_stencil(s))]:
        b=button(title,fn);footer.addWidget(b)
        if title=="Print":b.setToolTip("Print the current stencil using the system print dialog.")
    outer.addWidget(bottom)

def update_glass(s):
    for attr in ("iced_glass","iced_stack"):
        view=getattr(s,attr,None)
        if view is not None:
            view.set_image(s.preview)

def open_backstage(window):
    folder=Path(__file__).resolve().parents[3]/"backstage"/"input"
    if folder.is_dir(): QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
    else: QMessageBox.information(window,"Batch","Backstage input folder not found. The batch generator is not yet connected here.")

def open_gallery(window):
    folder=Path(__file__).resolve().parents[3]/"backstage"/"output"
    if not folder.is_dir():folder=Path.home()/"Pictures"
    if folder.is_dir():QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

def open_report(window):
    path,_=QFileDialog.getOpenFileName(window,"Open Dean evaluation report","","JSON reports (*.json)")
    if path:
        try:
            d=QDialog(window);d.setWindowTitle("The Dean — evaluation report");d.resize(660,450);v=QVBoxLayout(d);txt=QPlainTextEdit();txt.setReadOnly(True);txt.setPlainText(Path(path).read_text(encoding="utf-8"));v.addWidget(txt);d.exec()
        except OSError as e:QMessageBox.warning(window,"Report",str(e))

def open_settings(window,button):
    menu=next((a.menu() for a in window.menuBar().actions() if a.text()=="Appearance"),None)
    if menu: menu.exec(button.mapToGlobal(QPointF(0,button.height()).toPoint()))

def print_stencil(s):
    if s.preview is None:return s.message("No stencil to print.")
    from PySide6.QtPrintSupport import QPrinter,QPrintDialog
    from PySide6.QtGui import QPageSize
    from PySide6.QtCore import QSizeF
    from ..core import print_image
    w,h=map(float,s.sizebox.currentText().split(" × "))
    printer=QPrinter(QPrinter.PrinterMode.HighResolution)
    dialog=QPrintDialog(printer,s)
    if dialog.exec()!=QDialog.DialogCode.Accepted:return
    # Print at requested physical artwork size, centered on selected paper.
    image=image_pixmap(print_image(s.preview,w,h))
    dpi=printer.resolution();rect=printer.pageRect(QPrinter.Unit.DevicePixel)
    target=QRectF(rect.center().x()-w*dpi/2,rect.center().y()-h*dpi/2,w*dpi,h*dpi)
    if target.width()>rect.width() or target.height()>rect.height():
        return s.message("The selected paper is smaller than the requested stencil size.")
    p=QPainter(printer)
    if not p.isActive():return s.message("Could not start print job.")
    p.drawPixmap(target,image,QRectF(image.rect()));p.end()
