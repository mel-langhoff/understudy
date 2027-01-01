"""Icon Gold workspace: use existing controls and callbacks, do not replace jobs."""
from PySide6.QtCore import Qt,QObject,QEvent,QTimer
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QFormLayout,
    QScrollArea,QTabWidget,QLabel,QPushButton,QMenuBar,QGroupBox,QSizePolicy,QBoxLayout)


def scroll(widget):
    area=QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setWidget(widget)
    return area


def scroll_dialog(dialog):
    """Wrap a fully constructed custom dialog, including all bottom actions.

    Moving a layout between widgets is supported by Qt's QWidget.setLayout.
    Call only AFTER subclass construction (some subclasses insert rows).
    """
    if getattr(dialog,"_scroll26",None) is not None:return
    old=dialog.layout()
    if old is None:return
    content=QWidget()
    size=dialog.size()
    content.setLayout(old)
    outer=QVBoxLayout(dialog)
    outer.setContentsMargins(0,0,0,0)
    area=scroll(content)
    outer.addWidget(area)
    dialog._scroll26=area
    dialog.setMinimumSize(0,0)
    dialog.setSizeGripEnabled(True)
    screen=dialog.screen().availableGeometry()
    hint=content.sizeHint()
    dialog.resize(min(screen.width()-40,max(740,min(1150,max(size.width(),hint.width())))),
                  min(screen.height()-65,max(480,min(850,max(size.height(),hint.height())))))


def _clear(layout,keep):
    while layout.count():
        item=layout.takeAt(0)
        widget=item.widget()
        sub=item.layout()
        if widget is not None:
            if widget not in keep:
                widget.hide()
                widget.deleteLater()
        elif sub is not None:_clear(sub,keep)


def _label(text,tip=""):
    lab=QLabel(text)
    lab.setWordWrap(True)
    if tip:lab.setToolTip(tip)
    return lab


def _group(layout,title):
    widget=QGroupBox(title)
    inner=QVBoxLayout(widget);inner.setContentsMargins(10,12,10,10);inner.setSpacing(7)
    layout.addWidget(widget)
    return inner


def _field(layout,label,widget):
    # Stacked labels avoid the over-wide one-form-column design and expose help.
    lab=_label(label,widget.toolTip())
    lab.setBuddy(widget)
    widget.setAccessibleName(label)
    layout.addWidget(lab);layout.addWidget(widget)
    return lab


def _row(layout,*widgets):
    row=QHBoxLayout()
    for w in widgets:
        row.addWidget(w)
    layout.addLayout(row)
    return row


def _button(layout,text,fn,tip):
    b=QPushButton(text);b.clicked.connect(fn);b.setToolTip(tip);layout.addWidget(b);return b


def fidelity_preset(host):
    # CPU finish selection only. Never override subject, guide or sampler.
    host.ink_mode.setCurrentText("Portrait fidelity")
    host.status.setText("Optional finish selected. Sampler and reference unchanged; next generation uses the original Intelligent ink prompt.")


class Responsive(QObject):
    def __init__(self,host,area,layout):
        super().__init__(host)
        self.area=area;self.layout=layout
        area.viewport().installEventFilter(self)
        QTimer.singleShot(0,self.update)
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.Resize:self.update()
        return False
    def update(self):
        direction=QBoxLayout.Direction.LeftToRight if self.area.viewport().width()>=880 else QBoxLayout.Direction.TopToBottom
        if self.layout.direction()!=direction:self.layout.setDirection(direction)


def rebuild(host):
    # Reuse the already wired widget instances, so worker progress, state,
    # history, selection and approval behavior remain unchanged.
    names="""left right edge strength cfg denoise steps isolate guidance lock_faces repair seed notes
        binary threshold level bypass progress status generate_btn cancel_btn apply_btn save_btn folder_btn
        portrait style_button reset_style gallery six frame ink_mode auto_detail mouth202 face_detail23
        face_value23 face_label23 subject18 guide18 preview18 scene_note crop24 crop_button24
        resume10 refine10 face19 fit14 archive undo10 preset19 compare17 percent16 mask_btn25
        mask_clear25 mask_state25""".split()
    items={name:getattr(host,name) for name in names if isinstance(getattr(host,name,None),QWidget)}
    hidden={name:w.isHidden() for name,w in items.items()}
    old=host.layout()
    for w in items.values():w.setParent(host)
    _clear(old,set(items.values()))
    old.setContentsMargins(10,8,10,8);old.setSpacing(8)
    host.setWindowTitle("Icon Gold 29.1 · Alphonse Art Direction 30.1")

    menu=QMenuBar(host);menu.setNativeMenuBar(False)
    host._menus26=[]
    def menu_item(m,text,btn):
        action=m.addAction(text);action.triggered.connect(btn.click)
        host._menus26.append((action,btn))
    photo=menu.addMenu("Photo")
    menu_item(photo,"Edit background / Edge finder…",host.mask_btn25)
    menu_item(photo,"Discard edited mask",host.mask_clear25)
    menu_item(photo,"Preview / manual crop…",host.crop_button24)
    take=menu.addMenu("Generate")
    menu_item(take,"Generate stencil",host.generate_btn)
    menu_item(take,"Cancel generation",host.cancel_btn)
    menu_item(take,"Reopen matching take",host.resume10)
    edit=menu.addMenu("Refine")
    for title,btn in (("All ink finishes…",host.compare17),("Facial likeness…",host.face19),
                     ("Draw / erase…",host.refine10),("Fit expression (CPU)…",host.fit14),
                     ("Revisions…",host.archive),("Undo refinement",host.undo10)):
        menu_item(edit,title,btn)
    export=menu.addMenu("Export")
    for title,btn in (("Save PNG…",host.save_btn),("Use in Studio",host.apply_btn),
                      ("Open run folder",host.folder_btn)):
        menu_item(export,title,btn)
    for m in (photo,take,edit,export):
        m.aboutToShow.connect(lambda:sync_menu(host))
    old.setMenuBar(menu)
    host.menu26=menu
    # These are the actual existing controls, always visible above every tab.
    host.crop_button24.setText("Preview / draw crop…")
    host.mask_btn25.setText("Edge finder / edit background…")
    _row(old,host.crop_button24,host.mask_btn25)

    work=QWidget();body=QHBoxLayout(work);body.setContentsMargins(0,0,3,0);body.setSpacing(12)
    preview=QWidget();view=QVBoxLayout(preview);view.setContentsMargins(0,0,0,0)
    pictures=QHBoxLayout();view.addLayout(pictures,1)
    for label,canvas in (("Prepared photo",host.left),("Stencil preview",host.right)):
        pane=QGroupBox(label);p=QVBoxLayout(pane);p.setContentsMargins(6,12,6,6)
        canvas.setMinimumSize(210,270);p.addWidget(canvas,1);pictures.addWidget(pane,1)
    proof=_group(view,"Print proof · CPU")
    host.binary.setText("Pure black && white proof")
    _row(proof,host.binary,host.bypass)
    _row(proof,_label("Ink threshold",host.threshold.toolTip()),host.threshold,host.level)
    body.addWidget(preview,3)
    preview.setMinimumWidth(460)
    tabs=QTabWidget();host.tabs26=tabs;tabs.setMinimumWidth(365)
    tabs.setMinimumHeight(365)
    body.addWidget(tabs,2)
    def tab(name):
        page=QWidget();v=QVBoxLayout(page);v.setContentsMargins(8,8,8,8);v.setSpacing(8)
        area=scroll(page);tabs.addTab(area,name);return v

    prep=tab("Prepare")
    _field(prep,"Subject",host.subject18)
    host.preset19.setText("Gold portrait settings (25.0)")
    prep.addWidget(host.preset19)
    from .portrait29 import attach as attach29
    attach29(host,prep)
    _field(prep,"Style reference (optional)",host.guide18)
    _row(prep,host.preview18)
    bg=_group(prep,"Background")
    bg.addWidget(host.isolate)
    bg.addWidget(host.mask_state25);bg.addWidget(host.mask_clear25)
    framing=_group(prep,"Crop && framing")
    _field(framing,"Crop mode",host.crop24)
    framing.addWidget(host.frame)
    prep.addStretch()

    style=tab("Style && ink")
    _field(style,"Ink finish",host.ink_mode)
    style.addWidget(host.compare17)
    host.fidelity26=_button(style,"Try Portrait fidelity finish · CPU",lambda:fidelity_preset(host),
        "Optional finish only. Uses the original Intelligent ink generation prompt; no sampler or style-reference changes.")
    _row(style,host.face_label23,host.face_value23)
    style.addWidget(host.face_detail23)
    _field(style,"Extra directions (optional)",host.scene_note)
    style.addWidget(host.notes)
    for name in ("portrait","guidance","gallery","six","style_button","reset_style"):
        if name in items:style.addWidget(items[name])
    style.addStretch()

    faces=tab("Refine")
    presets=_group(faces,"Portrait generation settings")
    presets.addWidget(host.lock_faces)
    presets.addWidget(host.auto_detail)
    _field(presets,"Mouth / expression",host.mouth202)
    edits=_group(faces,"Edit the current drawing")
    for w in (host.face19,host.fit14,host.refine10,host.undo10,host.archive,host.resume10):edits.addWidget(w)
    faces.addStretch()

    advanced=tab("Advanced")
    for label,name in (("Resolution (long edge)","edge"),("Icon strength","strength"),
                       ("Denoise","denoise"),("CFG","cfg"),("Steps","steps"),("Seed","seed")):
        _field(advanced,label,items[name])
    advanced.addWidget(host.repair)
    advanced.addStretch()

    host.work_scroll26=scroll(work)
    old.addWidget(host.work_scroll26,1)
    host.responsive26=Responsive(host,host.work_scroll26,body)
    # Compact, independently scrollable footer keeps primary actions and
    # numerical progress visible even while scrolling long settings.
    foot=QWidget();footer=QVBoxLayout(foot);footer.setContentsMargins(3,2,3,2)
    host.progress.setFormat("Overall · %p%")
    footer.addWidget(host.progress)
    host.percent16.hide()
    host.status.setWordWrap(True)
    footer.addWidget(host.status)
    grid=QGridLayout();footer.addLayout(grid)
    for i,b in enumerate((host.generate_btn,host.cancel_btn,host.apply_btn,host.save_btn,host.folder_btn)):
        grid.addWidget(b,i//3,i%3)
    host.footer26=scroll(foot);host.footer26.setMaximumHeight(210)
    host.footer26.setMinimumHeight(100)
    # A long report message can scroll instead of forcing the dialog offscreen.
    old.addWidget(host.footer26)
    for name,w in items.items():
        w.setVisible(not hidden[name])
    from .subjects18 import sync
    sync(host,bool(host.work))
    host.repair.hide();host.percent16.hide()
    # Legacy 'portrait' can be deliberately chosen in Manual subject mode.
    host.subject18.currentIndexChanged.connect(lambda *_:subject_display(host))
    subject_display(host)
    from .help15 import bind
    bind(host)
    for lab in host.findChildren(QLabel):
        buddy=lab.buddy()
        if buddy is not None:
            lab.setToolTip(buddy.toolTip())
            for signal in ("valueChanged","currentIndexChanged"):
                if hasattr(buddy,signal):
                    getattr(buddy,signal).connect(lambda *_,l=lab,b=buddy:l.setToolTip(b.toolTip()))
    from .ui27 import attach as attach27
    attach27(host,prep,style,faces,advanced,menu)
    try:
        from .direction30_ui import attach as attach30
        attach30(host,prep,menu)
    except Exception as exc:
        # An unavailable optional director must never prevent the original Gold dialog.
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(host,"Optional Art Direction unavailable",str(exc))
    try:
        from .direction33_ui import attach as attach33
        attach33(host,prep,menu)
    except Exception as exc:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(host,"Optional Icon 33 unavailable",str(exc))
    try:
        from .unchained34_ui import attach as attach34
        attach34(host,prep,menu)
    except Exception as exc:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(host,"Optional Icon 34 unavailable",str(exc))
    try:
        from .director343_ui import attach as attach343
        attach343(host,prep,menu)
    except Exception as exc:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(host,"Optional Icon Director unavailable",str(exc))
    host.setMinimumSize(0,0)

def subject_display(host):
    host.mouth202.setVisible(host.subject18.currentData() in ("","Portraits"))

def sync_menu(host):
    for action,btn in getattr(host,"_menus26",[]):
        action.setEnabled(btn.isEnabled())
