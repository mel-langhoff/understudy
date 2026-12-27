"""Shared Understudy Studio presentation; all work delegates to existing slots."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QWidget,QFrame,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,QGridLayout,
    QScrollArea,QSplitter,QCheckBox,QSlider,QComboBox,QSpinBox,QStackedWidget,
    QButtonGroup,QToolButton,QSizePolicy
)
from .iced_studio import GlassView, print_stencil

def frame(name="atelierCard"):
    f=QFrame();f.setObjectName(name);return f

def heading(text):
    l=QLabel(text);l.setObjectName("heading");return l

def muted(text):
    l=QLabel(text);l.setObjectName("muted");l.setWordWrap(True);return l

def column(parent,margin=9,spacing=5):
    box=QVBoxLayout(parent);box.setContentsMargins(margin,margin,margin,margin);box.setSpacing(spacing);return box

def button(text,fn,primary=False,accent=None):
    b=QPushButton(text);b.setMinimumHeight(32)
    if primary:b.setObjectName("primary")
    if accent:b.setProperty("accent",accent)
    b.clicked.connect(fn);return b

def section(parent_layout,title):
    parent_layout.addWidget(heading(title))
    card=frame()
    box=column(card,7,5);parent_layout.addWidget(card)
    return box

def disclosure(title,parent_layout,initial=False):
    toggle=QToolButton();toggle.setText(title);toggle.setCheckable(True);toggle.setChecked(initial)
    toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    toggle.setArrowType(Qt.ArrowType.DownArrow if initial else Qt.ArrowType.RightArrow)
    toggle.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
    toggle.setMinimumHeight(32)
    parent_layout.addWidget(toggle)
    content=frame();box=column(content,7,5);parent_layout.addWidget(content)
    content.setVisible(initial)
    def changed(on):
        content.setVisible(on)
        toggle.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
    toggle.toggled.connect(changed)
    return toggle,content,box

def compact_window(w,logo_path):
    # Existing header buttons and their signals stay connected.
    h=w.iced_header_layout
    h.setContentsMargins(9,4,9,4);h.setSpacing(6)
    w._atelier_header.setMaximumHeight(58)
    w.brand_logo.setPixmap(QPixmap(str(logo_path)).scaled(28,28,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    w.brand_logo.show();w.brand_title.show();w.brand_subtitle.hide();w.brand_wordmark.hide()
    w.studio_button.setText("Studio");w.layer_button.setText("Layer Lab")
    for b in [w.studio_button,w.layer_button,*w.iced_nav,w.new_button]:
        b.show();b.setMinimumHeight(30);h.setStretchFactor(b,0)
    w.local_label.hide();w.new_button.setText("+ New")
    if hasattr(w,"alphonse"):w.alphonse.refresh()
    h.invalidate()

def build_workspace(s,Canvas,open_lab,generate_for_studio,add_eraser_buttons,add_tools,connect_size):
    """Build once, regardless of theme. Preserve Studio's expected widget names."""
    s._built_iced=False
    s.iced_glass=s.iced_stack=None
    outer=QVBoxLayout(s);outer.setContentsMargins(5,5,5,5);outer.setSpacing(5)
    main=QSplitter(Qt.Orientation.Horizontal);main.setChildrenCollapsible(False)
    outer.addWidget(main,1)
    shell=frame("atelierRail");shell.setMinimumWidth(208);shell.setMaximumWidth(340)
    shell_box=column(shell,7,5)
    title=frame();title_box=column(title,8,2)
    title_box.addWidget(heading("Your project"));title_box.addWidget(muted("Import → Create → Refine → Export"))
    shell_box.addWidget(title)
    scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    rail=QWidget();rail.setObjectName("atelierTransparent");left=column(rail,1,7);scroll.setWidget(rail);shell_box.addWidget(scroll,1)
    main.addWidget(shell)
    imp=section(left,"1  Import")
    imp.addWidget(button("Open photograph",lambda:s.pick("photo")))
    imp.addWidget(button("Import existing stencil",lambda:s.pick("stencil")))
    # Background tools are the original callbacks, not replacements.
    add_eraser_buttons(s,imp,button)
    create=section(left,"2  Create")
    create.addWidget(button("Create stencil",lambda:open_lab(s),True))
    package=Path(__file__).resolve().parents[1]
    if (package/"costumes/gallery.py").is_file():
        def costumes():
            from ..costumes.gallery import show
            show(s)
        create.addWidget(button("Choose artistic style",costumes))
    else:
        create.addWidget(muted("Style references are selected in Stencil Lab."))
    refine=section(left,"3  Refine")
    add_tools(s,refine,button)
    _,_,tone=disclosure("Tone && ink",refine)
    s.binary=QCheckBox("Two-tone threshold");s.binary.toggled.connect(s.update_preview);s.binary.toggled.connect(s.mark_dirty)
    tone.addWidget(s.binary)
    s.sliders={};s.slider_labels={}
    for title,key,lo,hi,start in [("Brightness","brightness",30,200,100),("Contrast","contrast",30,230,100),("Threshold","threshold",0,255,128)]:
        row=QHBoxLayout();row.addWidget(QLabel(title));row.addStretch()
        value=QLabel(str(start));row.addWidget(value);tone.addLayout(row)
        slider=QSlider(Qt.Orientation.Horizontal);slider.setRange(lo,hi);slider.setValue(start)
        slider.setAccessibleName(title);tone.addWidget(slider);s.sliders[key]=slider;s.slider_labels[key]=value
        slider.valueChanged.connect(lambda n,v=value:v.setText(str(n)))
        slider.valueChanged.connect(s.update_preview);slider.valueChanged.connect(s.mark_dirty)
    row=QHBoxLayout();row.addWidget(button("Apply",s.apply_preview,True));row.addWidget(button("Reset",s.reset_controls));tone.addLayout(row)
    if (package/"opening_night/ui.py").is_file():
        def finish():
            from ..opening_night.ui import open_finish
            open_finish(s.window())
        refine.addWidget(button("Finishing Room",finish))
    advanced,s.advanced_body,more=disclosure("Advanced tools",left)
    s.advanced_toggle=advanced
    more.addWidget(button("Quick generation / Portrait Lab",lambda:generate_for_studio(s)))
    more.addWidget(button("Copy photo to editor",s.copy_photo))
    grid=QGridLayout();grid.setSpacing(4)
    for i,(title,key) in enumerate([("Crop","crop"),("Rotate","rotate"),("Mirror","mirror"),("Invert","invert"),("Thicker","bold"),("Thinner","thin")]):
        grid.addWidget(button(title,lambda checked=False,k=key:s.operation(k)),i//2,i%2)
    more.addLayout(grid)
    left.addStretch()
    out=section(shell_box,"4  Export & print")
    s.sizebox=QComboBox();s.sizebox.addItems(["4 × 6","6 × 4","8 × 10","8 × 14","14 × 8","10 × 16","16 × 10"])
    out.addWidget(QLabel("Print dimensions (inches)"));out.addWidget(s.sizebox)
    export_grid=QGridLayout();export_grid.setSpacing(4)
    for i,(caption,fn) in enumerate([("Save",lambda:s.save()),("PNG",s.export_png),("PDF",s.export_pdf),("Print",lambda:print_stencil(s))]):
        b=button(caption,fn);export_grid.addWidget(b,i//2,i%2)
    out.addLayout(export_grid)
    # Central canvas. The original and result objects never get recreated on theme switch.
    center=QWidget();center_box=column(center,1,6);center.setMinimumWidth(300)
    main.addWidget(center);main.setStretchFactor(0,0);main.setStretchFactor(1,1);main.setSizes([240,780])
    toolbar=frame();bar=QHBoxLayout(toolbar);bar.setContentsMargins(5,4,5,4);bar.setSpacing(4)
    tools_toggle=QPushButton("Tools");tools_toggle.setCheckable(True);tools_toggle.setChecked(True)
    tools_toggle.toggled.connect(shell.setVisible);bar.addWidget(tools_toggle)
    modes=QButtonGroup(center);modes.setExclusive(True);s.canvas_modes={}
    for name in ("Original","Stencil","Compare","Glass"):
        b=QPushButton(name);b.setCheckable(True);modes.addButton(b);s.canvas_modes[name]=b;bar.addWidget(b)
    bar.addStretch();center_box.addWidget(toolbar)
    stack=QStackedWidget();center_box.addWidget(stack,1)
    image_split=QSplitter(Qt.Orientation.Horizontal);image_split.setChildrenCollapsible(False);stack.addWidget(image_split)
    class ResultCanvas(Canvas):
        def set_image(self,im):
            existed=bool(getattr(self,"_has_result",False));super().set_image(im);self._has_result=im is not None
            if im is not None and not existed and hasattr(s,"_atelier_set_view"):s._atelier_set_view("Stencil")
    s.original=Canvas("Drop a photograph here")
    s.result=ResultCanvas("Create or import a stencil")
    cards=[]
    for title,canvas,key in [("Original photograph",s.original,"photo"),("Working stencil",s.result,"stencil")]:
        card=frame("canvasCard");box=column(card,6,5);box.addWidget(heading(title))
        canvas.setMinimumSize(125,150);box.addWidget(canvas,1);image_split.addWidget(card);cards.append(card)
        canvas.dropped.connect(lambda path,k=key:s.import_file(k,path))
    image_split.setSizes([400,400])
    glass=QWidget();glass_l=column(glass,2,6);stack.addWidget(glass)
    glass_row=QHBoxLayout()
    for title,stacked in [("Engraved glass preview",False),("Layer preview",True)]:
        card=frame("canvasCard");box=column(card,8,5);box.addWidget(heading(title))
        view=GlassView(stacked);box.addWidget(view,1)
        if stacked:
            s.iced_stack=view
            n=QSpinBox();n.setRange(1,20);n.setValue(10);n.setSuffix(" panes");box.insertWidget(1,n)
            n.valueChanged.connect(lambda value,v=view:(setattr(v,"panes",value),v.update()))
            box.addWidget(button("Open Layer Lab",lambda:s.window().send_layer()))
        else:
            from PySide6.QtGui import QColor
            s.iced_glass=view
            color=QComboBox();color.addItems(["Ruby","Amethyst","Emerald","Ice"]);box.insertWidget(1,color)
            color.currentIndexChanged.connect(lambda i,v=view:(setattr(v,"color",QColor(["#F82E92","#A65AFB","#24E5AA","#86DCFF"][i])),v.update()))
        glass_row.addWidget(card,1)
    glass_l.addLayout(glass_row,1)
    def select(name):
        if name not in s.canvas_modes:return
        s.canvas_modes[name].setChecked(True)
        stack.setCurrentIndex(1 if name=="Glass" else 0)
        if name!="Glass":
            cards[0].setVisible(name in ("Original","Compare"))
            cards[1].setVisible(name in ("Stencil","Compare"))
            if name=="Compare":image_split.setSizes([400,400])
            s.fit()
    s._atelier_set_view=select
    for name,b in s.canvas_modes.items():b.clicked.connect(lambda checked=False,n=name:select(n))
    select("Compare" if s.project.stencil is not None else "Original")
    footer=frame();foot=QHBoxLayout(footer);foot.setContentsMargins(6,4,6,4)
    for title,fn in [("Undo",s.undo),("Redo",s.redo),("Fit",s.fit)]:
        foot.addWidget(button(title,fn))
    foot.addStretch();center_box.addWidget(footer)
    s.info=muted("");center_box.addWidget(s.info)
    connect_size(s)
    s.sync()

def collapse_lab_options(dialog,col):
    """Keep actual LabOptions widgets, move technical options into a closed section."""
    names=("compare","education","strength","detail","seed")
    widgets=[getattr(dialog,name,None) for name in names]
    widgets=[w for w in widgets if isinstance(w,QWidget) and col.indexOf(w)>=0]
    if not widgets:return
    idx=col.indexOf(widgets[0])
    wrapper=QWidget();wrapper.setObjectName("atelierTransparent")
    lay=column(wrapper,0,4)
    dialog.advanced_toggle,dialog.advanced_body,box=disclosure("Advanced generation settings",lay)
    for widget in widgets:
        col.removeWidget(widget);box.addWidget(widget)
    col.insertWidget(idx,wrapper)
    note=getattr(dialog.parent(),"_atelier_note","")
    if note and not dialog.notes.toPlainText().strip():dialog.notes.setPlainText(note)
