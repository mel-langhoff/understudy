"""Additive Qt dialog using installed Studio project and Cabaret sidebar."""
import io,json,sys,time,uuid,subprocess
from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt,QProcess,QTimer,QRect,QPoint,QProcessEnvironment,Signal,QSettings,QSize
from PySide6.QtGui import QPixmap,QPainter,QPen,QColor,QIcon
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QComboBox,QPlainTextEdit,QSpinBox,QCheckBox,QProgressBar,QMessageBox,QFileDialog,QInputDialog,QWidget,QScrollArea,QMenu,QSizePolicy)
from .ensemble import ENGINES,AUTO,FLUX,COMPARE,MAGE,KLEIN,SPECIALISTS,PROFILES,academy_path,rate,write,load_image,hash_bytes,png
from .legacy.academy import Academy,MATERIALS,STYLES
from .legacy.bridge import Bridge
from .refinement import edit,constrain
ROOT=Path.home()/"Documents/coding_projects/backstage"

class Canvas(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent);self.setMinimumSize(350,260);self.original=None;self.pix=None;self.drag=None;self.end=None;self.box=None
    def set_art(self,im):
        self.original=im.copy();b=io.BytesIO();im.convert("RGB").save(b,format="PNG");pix=QPixmap()
        if not pix.loadFromData(b.getvalue()) or pix.isNull():raise ValueError("Qt could not decode the candidate image")
        self.pix=pix;self.box=None;self.drag=None;self.end=None;self.update()
    def area(self):
        if self.pix is None or self.pix.isNull():return QRect()
        s=self.pix.size();s.scale(self.size(),Qt.AspectRatioMode.KeepAspectRatio);return QRect((self.width()-s.width())//2,(self.height()-s.height())//2,s.width(),s.height())
    def paintEvent(self,event):
        p=QPainter(self);p.fillRect(self.rect(),QColor("#1a1420"));a=self.area()
        if self.pix is not None and not self.pix.isNull():p.drawPixmap(a,self.pix)
        if self.drag and self.end:
            p.setPen(QPen(QColor("#ff77c8"),2));p.drawRect(QRect(self.drag,self.end).normalized())
        p.end()
    def mousePressEvent(self,e):
        if self.area().contains(e.position().toPoint()):self.drag=e.position().toPoint();self.end=self.drag;self.box=None;self.update()
    def mouseMoveEvent(self,e):
        if self.drag is not None and e.buttons()&Qt.MouseButton.LeftButton:self.end=e.position().toPoint();self.update()
    def mouseReleaseEvent(self,e):
        if self.drag is None or self.original is None:return
        self.end=e.position().toPoint();a=self.area();r=QRect(self.drag,self.end).normalized().intersected(a)
        if r.width()>3 and r.height()>3 and a.width() and a.height():
            w,h=self.original.size;x=max(0,int((r.left()-a.left())*w/a.width()));y=max(0,int((r.top()-a.top())*h/a.height()))
            x2=min(w,round((r.right()+1-a.left())*w/a.width()));y2=min(h,round((r.bottom()+1-a.top())*h/a.height()))
            if x2>x and y2>y:self.box=[x,y,x2-x,y2-y]
        self.update()

def button(row,text,fn):
    b=QPushButton(text);b.setAutoDefault(False);b.clicked.connect(fn);row.addWidget(b);return b

def fit_dialog(dialog,width=1160,height=790):
    screen=dialog.screen()
    if screen:
        available=screen.availableGeometry()
        width=min(width,max(360,available.width()-48))
        height=min(height,max(300,available.height()-72))
    dialog.resize(width,height)

def collapsible(parent_layout,title):
    toggle=QPushButton(title);toggle.setCheckable(True);parent_layout.addWidget(toggle)
    pane=QWidget();layout=QVBoxLayout(pane);layout.setContentsMargins(0,0,0,0)
    parent_layout.addWidget(pane);pane.hide();toggle.toggled.connect(pane.setVisible)
    return toggle,layout,pane

class PickCanvas(Canvas):
    picked=Signal(int)
    drawn=Signal()
    def __init__(self):
        super().__init__();self.setMinimumSize(180,145)
        self.boxes=[];self.selected=set();self.manual=False
    def area_box(self,b):
        a=self.area();w,h=self.original.size;x,y,bw,bh=b
        return QRect(a.x()+round(x*a.width()/w),a.y()+round(y*a.height()/h),
                     max(1,round(bw*a.width()/w)),max(1,round(bh*a.height()/h)))
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.original is None:return
        pen=QPainter(self)
        for i,b in enumerate(self.boxes):
            r=self.area_box(b);chosen=i in self.selected
            color=QColor("#f4a9ca" if chosen else "#d3b56c")
            pen.setPen(QPen(color,3 if chosen else 1));pen.drawRect(r)
            label=QRect(r.x(),r.y(),max(24,22+8*(len(str(i+1))-1)),22)
            pen.fillRect(label,color);pen.setPen(QColor("#191321"))
            pen.drawText(label,Qt.AlignmentFlag.AlignCenter,("✓" if chosen else "")+str(i+1))
        pen.end()
    def mousePressEvent(self,e):
        if self.manual:return super().mousePressEvent(e)
        if e.button()!=Qt.MouseButton.LeftButton or self.original is None:return
        a=self.area();pos=e.position().toPoint()
        if not a.contains(pos) or not a.width() or not a.height():return
        from .flow import click_index
        w,h=self.original.size
        index=click_index(self.boxes,((pos.x()-a.x())*w/a.width(),(pos.y()-a.y())*h/a.height()))
        if index is not None:self.picked.emit(index)
    def mouseMoveEvent(self,e):
        if self.manual:super().mouseMoveEvent(e)
    def mouseReleaseEvent(self,e):
        if not self.manual:return
        super().mouseReleaseEvent(e)
        if self.box:self.drawn.emit()
    def selection_box(self,b):
        self.box=b
        if b:
            r=self.area_box(b);self.drag=r.topLeft();self.end=r.bottomRight()
        else:self.drag=self.end=None
        self.update()
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if self.manual and self.box:self.selection_box(self.box)

class FaceRepairDialog(QDialog):
    """One visual workflow; automatic mapping with a clearly accessible manual path."""
    def __init__(self,parent,photo,base,engine,out):
        super().__init__(parent);self.photo=photo;self.base=base;self.out=out
        self.pairs=[];self.proposals=[];self.selected=set();self.root=None;self.mapping=None
        self.manual=False;self.cards=[];self.map_attempt=None
        self.setWindowTitle("Fix faces · Alphonse");fit_dialog(self,1150,770)
        outer=QVBoxLayout(self);outer.setContentsMargins(16,12,16,12);outer.setSpacing(8)
        intro=QLabel("Choose the people whose faces need fixing");intro.setObjectName("heading");outer.addWidget(intro)
        self.hint=QLabel("Finding matching faces in your photograph and stencil…");self.hint.setWordWrap(True);outer.addWidget(self.hint)
        row=QHBoxLayout();outer.addLayout(row,1)
        self.source=PickCanvas();self.target=PickCanvas()
        for title,canvas,im in (("Original photo",self.source,photo),("Current stencil",self.target,base)):
            col=QVBoxLayout();row.addLayout(col,1);col.addWidget(QLabel(title));col.addWidget(canvas,1);canvas.set_art(im)
            canvas.picked.connect(self.toggle)
        self.source.drawn.connect(self.source_drawn);self.target.drawn.connect(self.manual_changed)
        tools=QHBoxLayout();outer.addLayout(tools)
        self.scan=button(tools,"Find faces",self.start_auto);self.manualbtn=button(tools,"Draw face region instead",self.enter_manual)
        self.setup=button(tools,"Locate Makeup…",self.locate);self.setup.hide()
        self.stopmap=button(tools,"Cancel scan",self.cancel_scan);self.stopmap.hide()
        self.overlay=QCheckBox("Show facial guides");tools.addWidget(self.overlay);self.overlay.setEnabled(False);self.overlay.toggled.connect(self.show_overlay)
        tools.addStretch(1)
        self.scanprogress=QProgressBar();self.scanprogress.setRange(0,0);self.scanprogress.hide();outer.addWidget(self.scanprogress)
        self.card_scroll=QScrollArea();self.card_scroll.setWidgetResizable(True);self.card_scroll.setMaximumHeight(94)
        self.card_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        card_holder=QWidget();self.cardrow=QHBoxLayout(card_holder);self.cardrow.setContentsMargins(0,0,0,0)
        self.card_scroll.setWidget(card_holder);outer.addWidget(self.card_scroll);self.card_scroll.hide()
        self.manualbar=QWidget();manualrow=QHBoxLayout(self.manualbar);manualrow.setContentsMargins(0,0,0,0)
        self.addbtn=button(manualrow,"Add another face",self.add_manual);self.addbtn.setEnabled(False)
        button(manualrow,"Undo last selection",self.undo_manual);button(manualrow,"Clear current box",self.clear_boxes)
        outer.addWidget(self.manualbar);self.manualbar.hide()
        self.listing=QLabel("No faces selected");outer.addWidget(self.listing)
        self.note=QPlainTextEdit();self.note.setPlaceholderText("Optional: e.g. Keep her natural smile and lighten the shadows.");self.note.setMaximumHeight(65);outer.addWidget(self.note)
        _,advanced,_=collapsible(outer,"Advanced face settings")
        opts=QGridLayout();advanced.addLayout(opts)
        self.engine=QComboBox();self.engine.addItems([MAGE,KLEIN]);self.engine.setCurrentText(engine if engine in (MAGE,KLEIN) else MAGE)
        self.edge=QComboBox();self.edge.addItems(["512","640","768","1024"]);self.edge.setCurrentText("768")
        self.feather=QSpinBox();self.feather.setRange(0,25);self.feather.setValue(8);self.feather.setSuffix("%")
        self.binary=QCheckBox("Pure black/white in repaired face")
        self.threshold=QSpinBox();self.threshold.setRange(0,255);self.threshold.setValue(128)
        for i,(label,control) in enumerate((("Model",self.engine),("Face size",self.edge),("Blend",self.feather),("Threshold",self.threshold))):
            opts.addWidget(QLabel(label),0,i);opts.addWidget(control,1,i)
        opts.addWidget(self.binary,2,0,1,4)
        footer=QHBoxLayout();outer.addLayout(footer);button(footer,"Back",self.reject);footer.addStretch(1)
        self.runbtn=button(footer,"Fix selected faces",self.accept_checked);self.runbtn.setObjectName("primary");self.runbtn.setMinimumHeight(38);self.runbtn.setDefault(True);self.runbtn.setEnabled(False)
        QTimer.singleShot(0,self.start_auto)
    def detecting(self):
        return self.mapping is not None and self.mapping.state()!=QProcess.ProcessState.NotRunning
    def clear_cards(self):
        self.cards=[]
        while self.cardrow.count():
            item=self.cardrow.takeAt(0)
            if item.widget():item.widget().deleteLater()
        self.card_scroll.hide()
    def locate(self):
        root=QFileDialog.getExistingDirectory(self,"Locate existing Makeup Department",str(ROOT.parent))
        if root:self.start_auto(root)
    def start_auto(self,root=None):
        if self.detecting():return
        from .flow import makeup_candidates
        from .makeup_link import command
        settings=QSettings("Understudy","Director")
        root=root if isinstance(root,(str,Path)) else None
        if root is None:root=next(makeup_candidates(ROOT.parent,settings.value("makeupRoot","",type=str)),None)
        if not root:
            self.enter_manual("Automatic face matching is not set up. Draw a region now, or click Locate Makeup once.");self.setup.show();return
        try:
            attempt=self.out/("makeup-attempt-"+uuid.uuid4().hex[:8])
            args=command(root,"map",source=self.out/"input.png",base=self.out/"base.png",out=attempt)
        except Exception as e:
            self.enter_manual("Makeup unavailable. Draw a region instead, or locate the installed Makeup folder.");self.setup.show();self.hint.setToolTip(str(e));return
        settings.setValue("makeupRoot",str(root));self.root=str(root);self.map_attempt=attempt
        self.manual=False;self.pairs=[];self.proposals=[];self.selected=set();self.clear_cards();self.manualbar.hide()
        self.overlay.setChecked(False);self.overlay.setEnabled(False);self.scan.setEnabled(False);self.manualbtn.setEnabled(False);self.setup.setEnabled(False)
        self.stopmap.show();self.scanprogress.show();self.runbtn.setEnabled(False)
        for canvas in (self.source,self.target):
            canvas.manual=False;canvas.boxes=[];canvas.selected=set();canvas.selection_box(None);canvas.update()
        self.hint.setText("Finding faces locally… no image generation yet.")
        self.mapping=QProcess(self);self.mapping.setWorkingDirectory(str(root))
        env=QProcessEnvironment.systemEnvironment();env.insert("PYTHONUTF8","1");env.insert("PYTHONUNBUFFERED","1");env.insert("HF_HUB_OFFLINE","1");env.insert("TRANSFORMERS_OFFLINE","1")
        self.mapping.setProcessEnvironment(env);self.mapping.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.mapping.finished.connect(self.scan_finished);self.mapping.errorOccurred.connect(self.scan_error)
        self.mapping.start(args[0],args[1:])
    def scan_cleanup(self):
        self.scan.setEnabled(True);self.manualbtn.setEnabled(True);self.setup.setEnabled(True);self.stopmap.hide();self.scanprogress.hide()
    def scan_error(self,*args):
        if not self.detecting():
            self.scan_cleanup();self.enter_manual("Face scan could not start. Draw a region instead.");self.setup.show()
    def scan_finished(self,code,*args):
        self.scan_cleanup()
        logs=bytes(self.mapping.readAllStandardOutput()).decode("utf8",errors="replace")
        (self.out/"makeup-detection.log").write_text(logs,encoding="utf8")
        if code!=0:
            self.enter_manual("Face scan stopped or failed. You can draw the face region instead.");self.setup.show();return
        try:
            from .makeup_link import proposed_pairs
            final=self.out/"makeup-maps"
            if final.exists():final.rename(self.out/("makeup-previous-"+uuid.uuid4().hex[:8]))
            self.map_attempt.rename(final)
            data=proposed_pairs(final);self.proposals=data["pairs"]
            if not self.proposals:
                self.enter_manual("No reliable matches found. Draw around the face in the photo; adjust the suggested stencil box.");return
            self.manual=False;self.overlay.setEnabled(True);self.setup.hide()
            self.hint.setText(f"Found {len(self.proposals)} possible matches. Click a face in either image or its thumbnail to select it. Check both images.")
            if data.get("unmatched_source"):self.hint.setText(self.hint.text()+" Unmatched faces can be fixed using Draw face region instead.")
            self.build_cards();self.refresh_auto()
        except Exception as e:
            self.enter_manual("Could not read face matches. Draw a face region instead.");self.hint.setToolTip(str(e))
    def build_cards(self):
        self.clear_cards()
        for i,pair in enumerate(self.proposals):
            x,y,w,h=pair["source"];im=self.photo.crop((x,y,x+w,y+h));im.thumbnail((52,52))
            b=io.BytesIO();im.convert("RGB").save(b,format="PNG");pix=QPixmap();pix.loadFromData(b.getvalue())
            card=QPushButton(QIcon(pix),f"Face {i+1}");card.setIconSize(QSize(48,48));card.setCheckable(True)
            card.clicked.connect(lambda checked=False,i=i:self.toggle(i));self.cardrow.addWidget(card);self.cards.append(card)
        self.cardrow.addStretch(1);self.card_scroll.show()
    def refresh_auto(self):
        self.pairs=[self.proposals[i] for i in sorted(self.selected)]
        for canvas,key in ((self.source,"source"),(self.target,"target")):
            canvas.boxes=[p[key] for p in self.proposals];canvas.selected=set(self.selected);canvas.update()
        for i,card in enumerate(self.cards):card.setChecked(i in self.selected)
        self.update_footer()
    def toggle(self,index):
        if self.manual or self.detecting():return
        from .flow import toggle_pair
        try:self.selected=toggle_pair(self.proposals,self.selected,index,self.photo.size,self.base.size)
        except ValueError as e:self.hint.setText(str(e))
        self.refresh_auto()
    def show_overlay(self,checked):
        if self.manual:return
        try:
            root=self.out/"makeup-maps"
            self.source.set_art(load_image(root/"source/contours.png") if checked else self.photo)
            self.target.set_art(load_image(root/"base/contours.png") if checked else self.base)
        except Exception as e:self.hint.setText(str(e))
    def enter_manual(self,message=None):
        if self.detecting():return
        self.overlay.setChecked(False);self.overlay.setEnabled(False);self.manual=True;self.pairs=[];self.selected=set();self.clear_cards();self.manualbar.show()
        for canvas,im in ((self.source,self.photo),(self.target,self.base)):
            canvas.manual=True;canvas.set_art(im);canvas.boxes=[];canvas.selected=set();canvas.update()
        self.hint.setText(message if isinstance(message,str) else "Draw a rectangle around a face in the photo. Check or adjust the matching box on the stencil, then click Fix face.")
        self.manual_changed()
    def source_drawn(self):
        if not self.manual:return
        from .flow import projected_box
        suggestion=projected_box(self.source.box,self.photo.size,self.base.size)
        self.target.selection_box(suggestion);self.manual_changed()
    def manual_changed(self):
        if not self.manual:return
        for canvas,key in ((self.source,"source"),(self.target,"target")):
            canvas.boxes=[p[key] for p in self.pairs];canvas.selected=set(range(len(self.pairs)));canvas.update()
        self.addbtn.setEnabled(bool(self.source.box and self.target.box));self.update_footer()
    def clear_boxes(self):
        self.source.selection_box(None);self.target.selection_box(None);self.manual_changed()
    def undo_manual(self):
        if self.pairs:self.pairs.pop()
        self.clear_boxes()
    def pending(self):
        if self.manual and self.source.box and self.target.box:return {"source":list(self.source.box),"target":list(self.target.box)}
        return None
    def add_manual(self):
        item=self.pending()
        if item is None:return False
        from .portrait import validate_pairs
        try:validate_pairs(self.pairs+[item],self.photo.size,self.base.size)
        except ValueError as e:self.hint.setText(str(e));return False
        self.pairs.append(item);self.clear_boxes();return True
    def update_footer(self):
        pending=self.pending();n=len(self.pairs)+(1 if pending else 0)
        self.listing.setText(f"{n} face{'s' if n!=1 else ''} selected" if n else "No faces selected")
        self.runbtn.setText(f"Fix {n} face{'s' if n!=1 else ''}" if n else "Fix selected faces")
        self.runbtn.setEnabled(n>0 and not self.detecting())
    def accept_checked(self):
        if self.detecting():return
        if len(self.note.toPlainText())>1500:self.hint.setText("Keep the direction under 1500 characters.");return
        if self.manual and (self.source.box or self.target.box):
            if not self.pending():self.hint.setText("Select the corresponding face in both images.");return
            if not self.add_manual():return
        if self.pairs:self.accept()
    def settings(self):
        return {"portrait_pairs":self.pairs,"engine":self.engine.currentText(),"face_edge":int(self.edge.currentText()),
                "feather":self.feather.value(),"binary":self.binary.isChecked(),"threshold":self.threshold.value(),
                "direction":self.note.toPlainText().strip(),**({"landmark_root":self.root} if not self.manual else {})}
    def cancel_scan(self):
        if self.detecting():self.mapping.kill()
    def reject(self):
        if self.detecting():self.cancel_scan();self.hint.setText("Stopping scan… close again when it stops.");return
        super().reject()
    def closeEvent(self,event):
        if self.detecting():self.cancel_scan();event.ignore();return
        super().closeEvent(event)

def bb_react(panel,event):
    try:
        from ..themes.atelier_reactions import react
        react(panel,event)
    except Exception:pass

def bb_mirror(panel, parent):
    """Small read-only live portrait while the modal covers the sidebar."""
    from PySide6.QtWidgets import QLabel
    from PySide6.QtCore import QTimer,Qt,QRectF
    view=QLabel(parent);view.setFixedSize(84,44)
    view.setAlignment(Qt.AlignmentFlag.AlignCenter);view.setAccessibleName("Alphonse's reaction")
    mascot=getattr(panel,"mascot",None)
    if mascot is None:
        view.hide();return view
    timer=QTimer(view);timer.setInterval(100)
    def refresh():
        if not view.isVisible():return
        try:
            pix=mascot.grab()
            rect=getattr(mascot,"_bird_rect",None)
            if rect is not None and not rect.isEmpty():
                dpr=pix.devicePixelRatio();region=QRectF(rect.x()*dpr,rect.y()*dpr,rect.width()*dpr,rect.height()*dpr).toAlignedRect().intersected(pix.rect())
                if not region.isEmpty():pix=pix.copy(region)
            if not pix.isNull():
                pix.setDevicePixelRatio(1);view.setPixmap(pix.scaled(view.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        except (RuntimeError,AttributeError):pass
    timer.timeout.connect(refresh);timer.start()
    return view

class Workshop(QDialog):
    def __init__(self,panel,studio,draft,fresh=False):
        super().__init__(panel);self.panel=panel;self.studio=studio;self.setWindowTitle("Alphonse · Director 8.4 — Studio Flow");fit_dialog(self)
        self.setModal(True);self.root=ROOT;self.process=None;self.folder=None;self.report=None;self.buffer="";self.started=None;self.protected=None;self.editbox=None;self.current=None;self.snapshot=None
        photo=studio.project.generation_photo();stencil=studio.project.stencil
        self.photo=photo.copy() if photo is not None else None;self.stencil=stencil.copy() if stencil is not None else None
        if self.photo is None and self.stencil is None:raise ValueError("Import a photo or stencil in Studio first.")
        outer=QVBoxLayout(self);outer.setContentsMargins(14,8,14,8);outer.setSpacing(5)
        toolbar=QHBoxLayout();outer.addLayout(toolbar)
        heading=QLabel("Make a stencil");heading.setObjectName("heading");toolbar.addWidget(heading);toolbar.addStretch(1)
        self.group_count=QSpinBox();self.group_count.setRange(1,100);self.group_count.setValue(4);self.group_count.setSuffix(" people");self.group_count.valueChanged.connect(self.update_group_count)
        toolbar.addWidget(self.group_count);button(toolbar,"Group preset",self.group_preset)
        self.more=QPushButton("Tools ▾");toolbar.addWidget(self.more);menu=QMenu(self.more);self.more.setMenu(menu)
        for label,fn in (("Open saved take",self.load_saved),("Open run folder",self.open_folder),("Rate current take",self.rate),("Refine pixels",self.refine),("Repair lettering",self.letter),("Use existing face donor",self.makeup),("Teach Alphonse",self.teach),("Start ComfyUI",self.start_backend)):
            action=menu.addAction(label);action.triggered.connect(fn)
        row=QHBoxLayout();outer.addLayout(row,1)
        left=QVBoxLayout();right=QVBoxLayout();row.addLayout(left,1);row.addLayout(right,1)
        self.left_title=QLabel("Original photo");left.addWidget(self.left_title)
        self.canvas=Canvas();self.canvas.setMinimumSize(180,145);left.addWidget(self.canvas,1)
        right.addWidget(QLabel("Stencil preview"))
        self.result=Canvas();self.result.setMinimumSize(180,145);right.addWidget(self.result,1)
        self.candidates=QComboBox();self.candidates.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.candidates.setMinimumContentsLength(16);self.candidates.setPlaceholderText("Generated takes appear here");self.candidates.currentIndexChanged.connect(self.show_candidate);self.candidates.activated.connect(lambda _i:bb_react(self.panel,"selected") if self.current is not None else None);outer.addWidget(self.candidates)
        self.metrics=QLabel("");self.metrics.setWordWrap(True);self.metrics.setMaximumHeight(30);outer.addWidget(self.metrics)
        self.reviewbar=QHBoxLayout();outer.addLayout(self.reviewbar)
        self.beforebtn=button(self.reviewbar,"Restore previous preview",self.restore_preview);self.beforebtn.hide()
        self.ratebtn=button(self.reviewbar,"Rate",self.rate);self.ratebtn.setEnabled(False)
        self.applybtn=button(self.reviewbar,"Keep stencil",self.apply);self.applybtn.setObjectName("primary");self.applybtn.setEnabled(False)
        self.direction=QPlainTextEdit();self.direction.setPlaceholderText("Tell Alphonse what you want to draw or change.");self.direction.setPlainText(draft or "Convert the supplied photograph into professional pure black and white engraving stencil art. Preserve exact subject, expression, pose, proportions and accessories. Remove the background. Use elegant varied contours, selective solid black shadows, intentional white negative space. No gray washes, gradients, invented objects, borders or added lettering. Preserve existing readable lettering.");self.direction.setMinimumHeight(58);self.direction.setMaximumHeight(72);self.direction.textChanged.connect(lambda:bb_react(self.panel,"typing") if self.direction.toPlainText().strip() else None)
        outer.addWidget(QLabel("Artistic direction"));outer.addWidget(self.direction)
        _,advanced,_pane=collapsible(outer,"Advanced settings & region tools")
        modes=QHBoxLayout();advanced.addLayout(modes)
        self.revision=QCheckBox("Revise applied stencil");self.revision.setChecked(self.stencil is not None and (not fresh or self.photo is None));self.revision.setEnabled(self.stencil is not None and self.photo is not None);modes.addWidget(self.revision);self.revision.toggled.connect(self.reset_view);self.revision.clicked.connect(lambda _on:bb_react(self.panel,"compare"))
        button(modes,"Edit only selection",self.set_edit);button(modes,"Protect selection",self.set_protect);button(modes,"Clear regions",self.clear_regions)
        self.regions=QLabel("");self.regions.setWordWrap(True);advanced.addWidget(self.regions)
        opts=QGridLayout();advanced.addLayout(opts)
        def combo(label,items,i,j,default=None):
            opts.addWidget(QLabel(label),i,j);c=QComboBox();c.addItems(items)
            if default:c.setCurrentText(default)
            opts.addWidget(c,i,j+1);return c
        self.engine=combo("Engine",ENGINES,0,0,MAGE);self.profile=combo("Subject",PROFILES,0,2,"general");self.material=combo("Material",MATERIALS,0,4,"glass")
        self.style=combo("Style",STYLES,1,0,"general");self.style.activated.connect(lambda _i:bb_react(self.panel,"selected"));self.edge=combo("Size",["512","640","768","1024","1280"],1,2,"512")
        self.seed=QSpinBox();self.seed.setRange(0,2147483647);self.seed.setValue(42);opts.addWidget(QLabel("Seed"),1,4);opts.addWidget(self.seed,1,5)
        self.plan=QCheckBox("Academy guidance");self.vision=QCheckBox("AI critique");self.cache=QCheckBox("Reuse exact cached take");opts.addWidget(self.plan,2,0,1,2);opts.addWidget(self.vision,2,2,1,2);opts.addWidget(self.cache,2,4,1,2)
        self.confirm=QCheckBox("Confirm prompt conflict");opts.addWidget(self.confirm,3,0,1,3)
        self.diagnostics=QCheckBox("Department diagnostics");opts.addWidget(self.diagnostics,3,3,1,3)
        controls=QHBoxLayout();outer.addLayout(controls)
        self.go=button(controls,"Generate stencil",self.generate);self.go.setObjectName("primary");self.go.setMinimumHeight(38);self.go.setDefault(True)
        self.fixbtn=button(controls,"Fix faces…",self.portrait_repair);self.fixbtn.setMinimumHeight(38)
        self.stop=button(controls,"Cancel",self.cancel);self.stop.setEnabled(False);button(controls,"Close",self.reject)
        self.progress=QProgressBar();self.progress.setRange(0,4);self.progress.setValue(0);outer.addWidget(self.progress)
        self.status=QLabel("Generate a stencil, fix any faces, then keep the version you like.");self.status.setWordWrap(True);self.status.setMaximumHeight(55);footer=QHBoxLayout();footer.addWidget(self.status,1);footer.addWidget(bb_mirror(self.panel,self));outer.addLayout(footer)
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(250);self.reset_view();self.refresh_actions();bb_react(self.panel,"opening_tools")
    def reset_view(self):
        self.editbox=self.protected=None
        self.canvas.set_art(self.stencil if self.revision.isChecked() else self.photo or self.stencil);self.left_title.setText("Applied stencil" if self.revision.isChecked() else "Original photo");self.go.setText("Revise stencil" if self.revision.isChecked() else "Generate stencil");self.update_regions()
    def update_regions(self):self.regions.setText(f"Edit only: {self.editbox or 'whole image'} · Protect: {self.protected or 'none'}")
    def set_edit(self):
        if self.canvas.box:self.editbox=list(self.canvas.box);self.update_regions()
    def set_protect(self):
        if self.canvas.box:self.protected=list(self.canvas.box);self.update_regions()
    def clear_regions(self):
        self.editbox=self.protected=None;self.canvas.box=self.canvas.drag=self.canvas.end=None;self.canvas.update();self.update_regions()
    def tick(self):
        if self.started is not None:
            self.progress.setFormat(f"%v/%m · {time.monotonic()-self.started:.1f} s")
            self.check_report()
        self.refresh_actions()
        # A final report and a process-exit notification are independent.
        if self.report is not None and not self.busy():
            self.go.setEnabled(True);self.stop.setEnabled(False)
    def refresh_actions(self):
        busy=self.busy()
        self.fixbtn.setEnabled(not busy and self.photo is not None and (self.current is not None or self.stencil is not None))
        self.fixbtn.setToolTip("Repair the current preview without applying it first." if self.fixbtn.isEnabled() else "Generate a stencil first.")
        self.beforebtn.setVisible(self.snapshot is not None);self.beforebtn.setEnabled(not busy and self.snapshot is not None)
        self.more.setEnabled(not busy)
    def busy(self):return self.process is not None and self.process.state()!=QProcess.ProcessState.NotRunning
    def generate(self):
        if self.busy():return
        revision=self.revision.isChecked();base=self.stencil if revision else self.photo or self.stencil
        if base is None:return
        if (self.editbox or self.protected) and not revision:
            self.status.setText("Select Revise existing stencil to use exact region protection.");return
        if revision and not self.editbox and not self.protected:
            if QMessageBox.question(self,"Whole-image revision","No region is locked. The entire stencil may change. Continue?")!=QMessageBox.StandardButton.Yes:return
        if not self.direction.toPlainText().strip():self.status.setText("Enter a short artistic direction first.");return
        self.snapshot=None
        if not (self.editbox or self.protected):self.reset_view()
        out=self.root/"output/director8"/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
        (self.photo or self.stencil).save(out/"input.png");base.save(out/"base.png")
        r={"backstage":str(self.root),"source":str(out/"input.png"),"base":str(out/"base.png"),"engine":self.engine.currentText(),"direction":self.direction.toPlainText().strip(),"profile":self.profile.currentText(),"material":self.material.currentText(),"style":self.style.currentText(),"seed":self.seed.value(),"edge":int(self.edge.currentText()),"adapter":"","revision":revision,"edit_box":self.editbox,"protect_box":self.protected,"planning":self.plan.isChecked(),"vision":self.vision.isChecked(),"cache":self.cache.isChecked(),"confirm_conflict":self.confirm.isChecked(),"specialists":[]}
        if self.diagnostics.isChecked():
            r["stage_status"]=True
            r["casting_registry"]=str(self.root.parent/"understudy/casting-office-data/registry.json")
        write(out/"request.json",r);self.folder=out;self.report=None;self.candidates.clear();self.current=None;self.applybtn.setEnabled(False);self.ratebtn.setEnabled(False)
        self.process=QProcess(self);self.process.setWorkingDirectory(str(Path(__file__).resolve().parents[2]));env=QProcessEnvironment.systemEnvironment();env.insert("PYTHONUTF8","1");env.insert("PYTHONUNBUFFERED","1");self.process.setProcessEnvironment(env)
        self.process.readyReadStandardOutput.connect(self.on_output);self.process.readyReadStandardError.connect(self.on_error);self.process.finished.connect(self.worker_finished);self.process.errorOccurred.connect(self.proc_error);self.process.started.connect(lambda:bb_react(self.panel,"started"));self._bb_terminal=False
        self.buffer="";self.started=time.monotonic();self.go.setEnabled(False);self.stop.setEnabled(True);self.progress.setRange(0,0);self.status.setText("Starting orchestration…")
        self.process.start(sys.executable,["-B","-m","understudy2.director8.worker",str(out/"request.json")])
    def update_group_count(self,n):
        if not hasattr(self,"direction"):return
        import re
        current=self.direction.toPlainText();updated=re.sub(r"^Retain exactly the \d+ intended foreground people\.",f"Retain exactly the {n} intended foreground people.",current)
        if updated!=current:self.direction.setPlainText(updated)
    def group_preset(self):
        if self.busy():return
        from .portrait import GROUP_PROMPT
        self.direction.setPlainText(f"Retain exactly the {self.group_count.value()} intended foreground people. "+GROUP_PROMPT)
        self.edge.setCurrentText("1024");self.profile.setCurrentText("scene");self.plan.setChecked(False);self.vision.setChecked(False)
        if self.photo is not None:self.revision.setChecked(False)
        self.status.setText("Group prompt ready. Adjust people count if needed, then Generate.")
    def portrait_repair(self):
        if self.busy():return
        if self.photo is None:
            self.status.setText("Open a project with the original photograph first.");return
        # Repair the visible candidate directly, not the older applied stencil.
        base=self.current if self.current is not None else self.stencil
        if base is None:self.status.setText("Generate a stencil first.");return
        if self.current is not None and self.report is not None and self.report.get("source_sha256")!=hash_bytes(png(self.photo)):
            self.status.setText("This preview belongs to a different photo. Generate a matching stencil first.");return
        if self.editbox or self.protected:
            if QMessageBox.question(self,"Use face regions?","Face repair will use its own face masks instead of the current edit/protect rectangles. Continue?")!=QMessageBox.StandardButton.Yes:return
        out=self.root/"output/director8"/("portraits-"+time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
        self.photo.save(out/"input.png");base.save(out/"base.png")
        d=FaceRepairDialog(self,self.photo,base,self.engine.currentText(),out)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        self.snapshot={"folder":self.folder,"report":self.report,"current":base.copy(),"candidate":self.candidates.currentData()}
        self.clear_regions();self.canvas.set_art(base);self.left_title.setText("Before face repair")
        r={"backstage":str(self.root),"source":str(out/"input.png"),"base":str(out/"base.png"),
           "seed":self.seed.value(),"cache":self.cache.isChecked(),**d.settings()}
        write(out/"request.json",r);self.folder=out;self.report=None;self.candidates.clear();self.current=None;self.applybtn.setEnabled(False);self.ratebtn.setEnabled(False)
        self.process=QProcess(self);self.process.setWorkingDirectory(str(Path(__file__).resolve().parents[2]));env=QProcessEnvironment.systemEnvironment();env.insert("PYTHONUTF8","1");env.insert("PYTHONUNBUFFERED","1");self.process.setProcessEnvironment(env)
        self.process.readyReadStandardOutput.connect(self.on_output);self.process.readyReadStandardError.connect(self.on_error);self.process.finished.connect(self.worker_finished);self.process.errorOccurred.connect(self.proc_error);self.process.started.connect(lambda:bb_react(self.panel,"started"));self._bb_terminal=False
        self.buffer="";self.started=time.monotonic();self.go.setEnabled(False);self.stop.setEnabled(True);self.progress.setRange(0,0);self.status.setText("Repairing selected faces…")
        self.process.start(sys.executable,["-B","-m","understudy2.director8.worker",str(out/"request.json")])
    def restore_preview(self):
        if self.busy() or self.snapshot is None:return
        saved=self.snapshot;self.snapshot=None
        self.folder=saved["folder"];self.report=saved["report"]
        if self.report is not None and self.folder is not None:
            self.render_report(self.report)
            n=self.candidates.findData(saved["candidate"])
            if n>=0:self.candidates.setCurrentIndex(n)
        else:
            self.candidates.clear();self.ratebtn.setEnabled(False)
        self.current=saved["current"].copy();self.result.set_art(self.current);self.applybtn.setEnabled(True)
        self.reset_view();self.status.setText("Previous preview restored. Studio is unchanged.");self.refresh_actions();bb_react(self.panel,"compare")
    def on_output(self):
        self.buffer+=bytes(self.process.readAllStandardOutput()).decode("utf8",errors="replace")
        while "\n" in self.buffer:
            line,self.buffer=self.buffer.split("\n",1)
            try:
                e=json.loads(line);self.status.setText(e["message"]);v,t=e["value"],e["total"]
                self.progress.setRange(0,t if t>0 else 0);self.progress.setValue(v)
                if e.get("stage") in ("done","error","cancelled"):self.check_report()
            except (ValueError,KeyError,TypeError):pass
    def on_error(self):
        if self.folder:
            with (self.folder/"worker.log").open("ab") as f:f.write(bytes(self.process.readAllStandardError()))
    def bb_terminal(self,event):
        if not getattr(self,"_bb_terminal",True):
            self._bb_terminal=True
            bb_react(self.panel,event)
    def proc_error(self,error):
        if self.process.state()==QProcess.ProcessState.NotRunning and not self.report and not self.check_report():
            self.bb_terminal("failed");self.status.setText("Worker could not start: "+self.process.errorString());self.go.setEnabled(True);self.stop.setEnabled(False);self.started=None;self.progress.setRange(0,1)
            if self.snapshot is not None:
                self.current=self.snapshot["current"].copy();self.result.set_art(self.current);self.applybtn.setEnabled(True);self.ratebtn.setEnabled(False)
            self.refresh_actions()
    def check_report(self):
        """A completed report is the preview handoff, not QDialog or QProcess exit."""
        if self.folder is None or self.report is not None:return False
        try:rec=json.loads((self.folder/"report.json").read_text("utf8"))
        except (OSError,ValueError):return False
        if rec.get("status") not in ("complete_manual_review","failed_or_partial","cancelled"):return False
        self.render_report(rec)
        status=rec.get("status")
        self.bb_terminal("cancelled" if status=="cancelled" else "finished" if status=="complete_manual_review" and self._bb_preview_ready else "failed")
        return True
    def render_report(self,rec):
        self.report=rec;self.started=None
        self.stop.setEnabled(False);self.go.setEnabled(not self.busy())
        self.progress.setRange(0,1);self.progress.setValue(1);self.progress.setFormat(f"Finished · {rec.get('elapsed_seconds',0):.1f} s")
        self.current=None;self.applybtn.setEnabled(False);self.ratebtn.setEnabled(False)
        self.candidates.blockSignals(True)
        try:
            self.candidates.clear()
            for row in rec.get("candidates",[]):
                path=(self.folder/row["path"]).resolve()
                if path.is_relative_to(self.folder.resolve()) and path.is_file():
                    flags=row.get("quality",{}).get("errors",[])
                    self.candidates.addItem(row["kind"]+" · "+("technical flags" if flags else "ready to review"),row["path"])
            self.candidates.setCurrentIndex(0 if self.candidates.count() else -1)
        finally:self.candidates.blockSignals(False)
        from .flow import display_status
        self.status.setText(display_status(rec));self.status.setToolTip(str(rec.get("error","")))
        self._bb_preview_ready=False
        # Do not depend on a combobox signal when the first item already has index zero.
        for i in range(self.candidates.count()):
            self.candidates.blockSignals(True)
            try:self.candidates.setCurrentIndex(i)
            finally:self.candidates.blockSignals(False)
            if self.show_candidate():self._bb_preview_ready=True;break
        if self.current is None and self.snapshot is not None:
            self.current=self.snapshot["current"].copy();self.result.set_art(self.current);self.applybtn.setEnabled(True)
            self.metrics.setText("Previous preview shown; no new repair was produced.");self.ratebtn.setEnabled(False)
        elif not self.candidates.count():self.status.setText(self.status.text()+" · No saved candidate listed; see Tools → Open run folder.")
        self.refresh_actions()
        decision=rec.get("selection",{}).get("reason","")
        self.panel.history.appendPlainText("Alphonse · "+self.status.text()+(" · "+decision if decision else "")+"\n")
    def worker_finished(self,*args):
        # Different name from QDialog.finished, which is itself a Qt signal.
        self.on_output();self.started=None;self.go.setEnabled(True);self.stop.setEnabled(False)
        if self.report is None and not self.check_report():
            self.progress.setRange(0,1);self.progress.setValue(0)
            self.bb_terminal("failed");self.status.setText("The worker stopped without a result. See Tools → Open run folder.")
            if self.snapshot is not None:
                self.current=self.snapshot["current"].copy();self.result.set_art(self.current);self.applybtn.setEnabled(True)
                self.metrics.setText("Previous preview shown.");self.ratebtn.setEnabled(False)
            self.refresh_actions()
    def show_candidate(self,*args):
        self.current=None;self.applybtn.setEnabled(False);self.ratebtn.setEnabled(False)
        if not self.report or self.candidates.currentIndex()<0:return False
        rel=self.candidates.currentData();row=next((x for x in self.report.get("candidates",[]) if x["path"]==rel),None)
        if not row:return False
        p=(self.folder/rel).resolve()
        if not p.is_relative_to(self.folder.resolve()):return False
        try:
            im=load_image(p);self.result.set_art(im);self.current=im
        except Exception as exc:
            self.status.setText("Saved image could not be previewed: "+str(exc));return False
        q=row.get("quality",{});flags=q.get("errors",[])
        self.metrics.setText(f"{row.get('seconds',0):.2f}s · "+("; ".join(flags) or "Technical checks passed; likeness needs artist review.")+(" · "+row["visual_review"]["reason"] if "visual_review" in row else ""))
        self.metrics.setToolTip(self.metrics.text());self.applybtn.setEnabled(True);self.ratebtn.setEnabled(True)
        return True
    def load_saved(self):
        if self.busy():self.status.setText("Wait for current worker cleanup before opening a different saved run.");return
        root=self.root/"output/director8"
        latest=sorted(root.glob("*/report.json"),key=lambda p:p.stat().st_mtime,reverse=True) if root.is_dir() else []
        start=str(latest[0] if latest else root)
        path,_=QFileDialog.getOpenFileName(self,"Open saved Director report.json",start,"Run report (report.json);;JSON (*.json)")
        if not path:return
        try:
            p=Path(path).resolve();rec=json.loads(p.read_text("utf8"))
            if p.name!="report.json" or rec.get("status") not in ("complete_manual_review","failed_or_partial","cancelled"):
                raise ValueError("Select a terminal Director report.json")
            im=self.photo if self.photo is not None else self.stencil
            source_matches=im is not None and rec.get("source_sha256")==hash_bytes(png(im))
            if not source_matches and QMessageBox.question(self,"Confirm source","This saved run may belong to a different source. Open it for review anyway?")==QMessageBox.StandardButton.No:return
            self.snapshot=None;self.folder=p.parent;self.report=None;self.render_report(rec)
        except Exception as exc:self.status.setText("Cannot load saved take: "+str(exc))
    def cancel(self):
        if self.folder:(self.folder/"cancel.flag").touch();self.stop.setEnabled(False);self.status.setText("Cancellation requested. Native jobs interrupt when safe; legacy stages finish first.")
    def apply(self):
        if self.current is None:return
        if self.busy() and not (self.report and self.report.get("status")=="complete_manual_review"):return
        s=self.studio;s.project.change(self.current.copy());s.dirty=True;s.reset_controls();s.sync()
        self.stencil=self.current.copy();self.revision.setEnabled(True);self.revision.setChecked(True);self.reset_view()
        self.panel.history.appendPlainText("Alphonse · Take applied to Studio. Undo is available.\n");self.panel.status.setText("Director 8.4 · artist-approved take applied");self.status.setText("Kept in Studio. You can continue fixing faces or close.");bb_react(self.panel,"approved")
    def rate(self):
        if self.busy() or not self.ratebtn.isEnabled() or not self.report or self.candidates.currentIndex()<0:return
        score,ok=QInputDialog.getInt(self,"Artist rating","Suitability (1–5)",4,1,5)
        if ok:
            note,_=QInputDialog.getText(self,"Feedback","What worked or should change?")
            try:rate(self.root,self.report,self.candidates.currentData(),score,note);self.status.setText("Rating saved to existing Academy.")
            except Exception as e:self.status.setText(str(e))
    def open_folder(self):
        if self.folder:
            import os
            if os.name=="nt":os.startfile(str(self.folder))
    def refine(self):
        if self.busy() or self.stencil is None:return
        self.pixel_dialog(False)
    def letter(self):
        if self.busy() or self.stencil is None:return
        if not self.editbox:self.status.setText("Draw and set an edit rectangle around the sign first.");return
        self.pixel_dialog(True)
    def pixel_dialog(self,letter):
        try:
            if letter:
                word,ok=QInputDialog.getText(self,"Exact lettering","Enter the exact text"); 
                if not ok:return
                im=edit(self.stencil,edit_box=self.editbox,protect_box=self.protected,word=word)
            else:
                t,ok=QInputDialog.getInt(self,"Threshold","Higher = more black",128,0,255); 
                if not ok:return
                th,ok=QInputDialog.getInt(self,"Line thickness","Negative thinner, positive thicker",0,-3,3)
                if not ok:return
                sm,ok=QInputDialog.getInt(self,"Smoothing","Median filter radius",0,0,3)
                if not ok:return
                im=edit(self.stencil,t,th,sm,self.editbox,self.protected)
            self.current=im;self.result.set_art(im);self.applybtn.setEnabled(True);self.ratebtn.setEnabled(False);self.metrics.setText("Deterministic preview. Apply to Studio only when satisfied.")
        except Exception as e:self.status.setText(str(e))
    def teach(self):
        if self.busy():return
        a=Academy(academy_path(self.root));items=["Add artistic rule","Import PDF / text","Search curriculum","Open full Academy editor"]
        action,ok=QInputDialog.getItem(self,"Alphonse's Academy","Action",items,0,False)
        if not ok:return
        try:
            if action==items[0]:
                rule,ok=QInputDialog.getMultiLineText(self,"Teach","Artist-approved rule")
                if ok:a.rule(rule,self.material.currentText(),self.profile.currentText(),self.style.currentText());self.status.setText("Rule saved.")
            elif action==items[1]:
                path,_=QFileDialog.getOpenFileName(self,"Add knowledge","","Documents (*.pdf *.txt *.md)")
                if path:a.ingest(path);self.status.setText("Document indexed. Reviewed rules enter prompts; raw passages remain evidence.")
            elif action==items[2]:
                q,ok=QInputDialog.getText(self,"Search","Query")
                if ok:QMessageBox.information(self,"Retrieved passages", "\n\n".join(x["body"][:500] for x in a.retrieve(q)) or "No matches.")
            else:
                subprocess.Popen([sys.executable,"-B","-m","understudy2.director8.academy_window",str(a.path)],cwd=Path(__file__).resolve().parents[2])
        except Exception as e:self.status.setText(str(e))
    def makeup(self):
        if self.busy() or self.stencil is None or self.photo is None:
            self.status.setText("Makeup requires an original photograph and an applied base stencil.");return
        root=QFileDialog.getExistingDirectory(self,"Select existing Makeup Department repository")
        if not root:return
        donor,_=QFileDialog.getOpenFileName(self,"Select donor artwork","","Images (*.png *.jpg *.webp)")
        if not donor:return
        faces=[]
        for name in ("Source","Base","Donor"):
            n,ok=QInputDialog.getInt(self,name+" face","Face index (1-based; verify detected face order)",1,1,100)
            if not ok:return
            faces.append(n)
        out=self.root/"output/director8"/("makeup-"+uuid.uuid4().hex[:8]);out.mkdir(parents=True)
        self.photo.save(out/"input.png");self.stencil.save(out/"base.png")
        request={"makeup_root":root,"source":str(out/"input.png"),"base":str(out/"base.png"),"donor":donor,"faces":faces,"backstage":str(self.root),"edit_box":self.editbox,"protect_box":self.protected}
        write(out/"request.json",request)
        self.folder=out;self.report=None;self.candidates.clear();self.current=None;self.applybtn.setEnabled(False);self.ratebtn.setEnabled(False)
        self.process=QProcess(self);self.process.setWorkingDirectory(str(Path(__file__).resolve().parents[2]));env=QProcessEnvironment.systemEnvironment();env.insert("PYTHONUTF8","1");self.process.setProcessEnvironment(env)
        self.process.readyReadStandardOutput.connect(self.on_output);self.process.readyReadStandardError.connect(self.on_error);self.process.finished.connect(self.worker_finished);self.process.errorOccurred.connect(self.proc_error);self.process.started.connect(lambda:bb_react(self.panel,"started"));self._bb_terminal=False
        self.buffer="";self.started=time.monotonic();self.go.setEnabled(False);self.stop.setEnabled(True);self.progress.setRange(0,0);self.status.setText("Running existing Makeup Department; cancellation at safe boundary.")
        self.process.start(sys.executable,["-B","-m","understudy2.director8.worker",str(out/"request.json")])
    def start_backend(self):
        if self.busy():return
        from .klein_core import Client
        try:Client().json("/system_stats",timeout=2);self.status.setText("ComfyUI already running.");return
        except Exception:pass
        portable=self.root.parent/"ComfyUI_windows_portable";py=portable/"python_embeded/python.exe";main=portable/"ComfyUI/main.py"
        if not py.is_file() or not main.is_file():self.status.setText("Portable ComfyUI not found.");return
        try:
            logs=self.root/"output/director8";logs.mkdir(parents=True,exist_ok=True)
            with (logs/"comfy-start.log").open("ab") as f:subprocess.Popen([str(py),"-s",str(main),"--windows-standalone-build","--lowvram"],cwd=portable,stdout=f,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.status.setText("ComfyUI starting. Wait for server startup in comfy-start.log before generating.")
        except Exception as e:self.status.setText(str(e))
    def reject(self):
        if self.busy():self.status.setText("Cancel and wait for the worker to finish before closing.");return
        super().reject()
    def closeEvent(self,event):
        if self.busy():event.ignore();self.status.setText("Cancel and wait for worker completion.")
        else:super().closeEvent(event)

def project_key(s):
    if s is None:return None
    im=s.project.photo if s.project.photo is not None else s.project.stencil
    return (id(s),hash_bytes(png(im)) if im is not None else None)

def launch_for_studio(studio,fresh=True):
    """Every normal generation button must enter the winner workflow, not old Lab."""
    panel=getattr(studio.window(),"alphonse",None)
    if panel is None:
        studio.message("Director sidebar unavailable. Check Director installation; no legacy fallback.")
        return
    if studio.project.photo is None and studio.project.stencil is None:
        studio.message("Import a photo or stencil in Studio first.")
        return
    try:
        key,note=getattr(panel,"_ensemble_draft",(None,""))
        Workshop(panel,studio,note if key==project_key(studio) else "",fresh=fresh).exec()
    except Exception as e:QMessageBox.warning(panel,"Director 8.1",str(e))

def attach(panel):
    """Retain chat and animations; only current-project instructions are used."""
    if getattr(panel,"_ensemble_attached",False):return
    panel._ensemble_attached=True
    b=QPushButton("Direct / revise stencil");b.setObjectName("primary")
    panel.layout().addWidget(b)
    def draft(message):
        panel._ensemble_draft=(project_key(panel.window.current()),message)
        panel.status.setText("Direction ready · Create stencil or Direct / revise.")
    panel.message_submitted.connect(draft)
    def launch():
        s=panel.window.current()
        if s is None or panel.window.stack.currentIndex()!=0:panel.status.setText("Open a Studio project first.");return
        launch_for_studio(s,fresh=False)
    b.clicked.connect(launch);panel.status.setText("Director 8.4 · Generate, fix faces, keep stencil.")
