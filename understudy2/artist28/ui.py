"""Separate scrollable editing studio with typed, approval-only Alphonse."""
from pathlib import Path
import queue,threading,uuid
from PIL import Image,ImageOps
from PySide6.QtCore import Qt,QTimer,QRect
from PySide6.QtGui import QPainter,QPen,QColor,QPixmap,QImage
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QComboBox,QCheckBox,QPlainTextEdit,QScrollArea,QMessageBox,QInputDialog,QFileDialog)
from . import brain,edits

ROOT=Path(__file__).resolve().parents[3]
TITLES={"lighten":"Lighten ink","darken":"Darken ink","smooth":"Smooth contours",
    "despeckle":"Remove isolated black specks","pinholes":"Fill isolated white pinholes",
    "source_dark":"Recover photo-supported dark marks","source_light":"Open photo-supported highlights",
    "regenerate_region":"Redraw selected region · GPU","regenerate_face":"Makeup face repair · GPU"}
def button(layout,text,fn):
    b=QPushButton(text);b.clicked.connect(fn);layout.addWidget(b);return b
def label(layout,text):
    w=QLabel(text);w.setWordWrap(True);layout.addWidget(w);return w
def pix(image):
    rgb=image.convert("RGB");return QPixmap.fromImage(QImage(rgb.tobytes(),rgb.width,rgb.height,rgb.width*3,QImage.Format.Format_RGB888).copy())
def warn(w,e):QMessageBox.warning(w,"Interactive Artist",str(e))
def yes(w,title,text):return QMessageBox.question(w,title,text)==QMessageBox.StandardButton.Yes
class Canvas(QWidget):
    def __init__(self,owner,interactive=False):
        super().__init__();self.owner=owner;self.interactive=interactive;self.im=None;self.pm=None;self.start=None;self.end=None
        self.setMinimumSize(240,300)
    def set_image(self,image):
        self.im=image;self.pm=pix(ImageOps.contain(image,(1250,1250))) if image is not None else None;self.update()
    def bounds(self):
        if self.pm is None:return QRect()
        size=self.pm.size();size.scale(self.size(),Qt.AspectRatioMode.KeepAspectRatio)
        return QRect((self.width()-size.width())//2,(self.height()-size.height())//2,size.width(),size.height())
    def point(self,event):
        r=self.bounds();p=event.position() if hasattr(event,"position") else event.pos()
        if not r.width() or not r.height():return (0,0)
        return (max(0,min(self.im.width,round((p.x()-r.x())*self.im.width/r.width()))),
                max(0,min(self.im.height,round((p.y()-r.y())*self.im.height/r.height()))))
    def paintEvent(self,event):
        p=QPainter(self);p.fillRect(self.rect(),QColor("#29252c"))
        if self.pm is None:return
        r=self.bounds();p.drawPixmap(r,self.pm)
        if not self.interactive:return
        def overlay(box,color):
            l,t,rr,b=box;w,h=self.im.size
            p.setPen(QPen(QColor(color),2))
            p.drawRect(QRect(round(r.x()+l*r.width()/w),round(r.y()+t*r.height()/h),
                             round((rr-l)*r.width()/w),round((b-t)*r.height()/h)))
        for box in self.owner.selected:overlay(box,"#38bdf8")
        for box in self.owner.protected:overlay(box,"#ff327c")
        if self.start and self.end:overlay(self.box(),"#facc15")
    def box(self):
        a,b=self.start,self.end
        return min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton and self.interactive and self.im is not None and not self.owner.busy and self.owner.session.pending is None:
            self.start=self.end=self.point(e);self.update()
    def mouseMoveEvent(self,e):
        if self.start is not None:self.end=self.point(e);self.update()
    def mouseReleaseEvent(self,e):
        if self.start is None:return
        self.end=self.point(e);box=self.box();self.start=self.end=None
        if box[2]-box[0]>1 and box[3]-box[1]>1:self.owner.add_box(box)
        self.update()

class Artist(QDialog):
    def __init__(self,host):
        super().__init__(host);self.host=host;self.setWindowTitle("Understudy 28 · Alphonse Interactive Artist")
        self.setSizeGripEnabled(True);self.resize(1120,800)
        self.selected=[];self.protected=[];self.busy=False;self.history=[];self.events=queue.Queue();self.cancel=threading.Event();self.committed=False
        self.origin=brain.fingerprint(host.candidate())
        self.session=edits.Session(host.candidate(),ROOT/"backstage/output/interactive-artist"/uuid.uuid4().hex,brain.fingerprint(host.source))
        try:self.source=edits.load_prepared(ROOT,host);source_note="Verified photo from this take. Source-guided repairs available."
        except Exception as e:self.source=None;source_note="Cleanup only: "+str(e)
        self.prefs=brain.settings()
        outer=QVBoxLayout(self);self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);outer.addWidget(self.scroll)
        content=QWidget();self.scroll.setWidget(content);v=QVBoxLayout(content)
        label(v,"Alphonse · Interactive Artist | Version 28")
        label(v,"Drag blue editable regions and pink protected regions. Nothing changes until you preview and keep it. "+source_note)
        row=QHBoxLayout();v.addLayout(row)
        self.canvases=[]
        for title,interactive in (("Before · drag to select",True),("After · proposed proof",False),("Verified source photo",False)):
            c=QVBoxLayout();row.addLayout(c,1);label(c,title);canvas=Canvas(self,interactive);c.addWidget(canvas);self.canvases.append(canvas)
        self.before,self.after,self.photo=self.canvases
        self.photo.set_image(self.source)
        row=QHBoxLayout();v.addLayout(row);self.mode=QComboBox();self.mode.addItems(["Select editable region","Protect region"]);row.addWidget(self.mode)
        self.whole=button(row,"Select whole proof",self.select_whole)
        self.clear=button(row,"Clear selections / protection",self.clear_boxes)
        self.selection_note=label(v,"")
        self.inspect=button(v,"Inspect selected detail · enlarged comparison…",self.inspect_detail)
        row=QHBoxLayout();v.addLayout(row);self.model=QComboBox();self.model.addItems(brain.MODELS);self.model.setCurrentText(self.prefs["model"]);row.addWidget(self.model)
        self.persona=QComboBox();self.persona.addItems(list(brain.PERSONAS));self.persona.setCurrentText(self.prefs["persona"]);row.addWidget(self.persona)
        self.images=QCheckBox("Attach source + current proof to local Gemma");row.addWidget(self.images)
        self.rules=button(row,"Artistic preferences…",self.edit_rules)
        self.chat=QPlainTextEdit();self.chat.setReadOnly(True);self.chat.setMaximumBlockCount(120);self.chat.setMinimumHeight(120);v.addWidget(self.chat)
        self.chat.appendPlainText("Alphonse: Tell me what bothers you in the selected area, darling. I'll propose an edit; you decide.")
        self.input=QPlainTextEdit();self.input.setPlaceholderText("Example: clean up the stray dots without touching his eyes.");self.input.setMaximumHeight(82);v.addWidget(self.input)
        self.send=button(v,"Ask Alphonse · local text chat",self.ask)
        row=QHBoxLayout();v.addLayout(row);self.operation=QComboBox();row.addWidget(self.operation,2)
        for kind,title in TITLES.items():
            if self.source is not None or kind not in ("source_dark","source_light",*edits.GPU):self.operation.addItem(title,kind)
        self.value=QComboBox();row.addWidget(self.value);self.operation.currentIndexChanged.connect(self.values)
        self.preview=button(row,"Preview selected edit",self.preview_edit)
        self.remember=button(row,"Approve suggested rule",self.keep_rule);self.pending_rule=None
        self.status=label(v,"")
        row=QHBoxLayout();v.addLayout(row)
        self.keep=button(row,"Keep edit",self.keep_edit);self.discard=button(row,"Discard preview",self.discard_edit)
        self.undo=button(row,"Undo",self.undo_edit);self.redo=button(row,"Redo",self.redo_edit)
        self.stop=button(row,"Cancel job",self.stop_job)
        row=QHBoxLayout();v.addLayout(row)
        self.save=button(row,"Export approved PNG…",self.export)
        self.apply=button(row,"Use approved proof in Studio",self.apply_studio)
        self.close_btn=button(row,"Close",self.reject)
        self.model.currentIndexChanged.connect(self.sync);self.persona.currentIndexChanged.connect(self.sync)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(80)
        self.values();self.refresh();self.status.setText("Choose an editable region to begin. No model is required for manual CPU operations.")
    def values(self,*_):
        self.value.clear();self.value.addItems(edits.CHOICES[self.operation.currentData()])
    def sync(self,*_):
        pending=self.session.pending is not None;ready=not self.busy;not_pending=ready and not pending
        for w in (self.mode,self.whole,self.clear,self.model,self.persona,self.rules,self.input,self.send,self.operation,self.value):w.setEnabled(not_pending)
        self.images.setEnabled(not_pending and self.model.currentText()=="gemma3:4b")
        self.preview.setEnabled(not_pending and bool(self.selected))
        self.inspect.setEnabled(ready)
        self.remember.setEnabled(not_pending and self.pending_rule is not None)
        self.keep.setEnabled(ready and pending);self.discard.setEnabled(ready and pending)
        self.undo.setEnabled(not_pending and bool(self.session.history));self.redo.setEnabled(not_pending and bool(self.session.future))
        changed=brain.fingerprint(self.session.current)!=self.origin
        self.save.setEnabled(not_pending and changed);self.apply.setEnabled(not_pending and changed)
        self.stop.setEnabled(self.busy and getattr(self,"job_type","")=="edit");self.close_btn.setEnabled(ready)
        self.selection_note.setText(f"{len(self.selected)} editable region(s) · {len(self.protected)} protected region(s)")
    def refresh(self):
        self.before.set_image(self.session.current);self.after.set_image(self.session.pending[0] if self.session.pending else self.session.current);self.sync()
    def add_box(self,box):
        (self.protected if self.mode.currentIndex()==1 else self.selected).append(box);self.sync()
    def select_whole(self):
        self.selected=[(0,0,*self.session.current.size)];self.before.update();self.sync()
    def clear_boxes(self):
        self.selected=[];self.protected=[];self.before.update();self.sync()
    def start_job(self,kind,fn):
        if self.busy:return
        self.cancel.clear();self.busy=True;self.job_type=kind;self.sync()
        def worker():
            try:self.events.put(("done",kind,fn()))
            except Exception as e:self.events.put(("error",kind,str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def poll(self):
        while True:
            try:t,k,data=self.events.get_nowait()
            except queue.Empty:return
            if t=="progress":self.status.setText(data);continue
            self.busy=False
            if t=="error":self.status.setText("Previous artwork unchanged. "+data)
            elif k=="chat":
                self.chat.appendPlainText("Alphonse: "+data["reply"]);self.history.append({"role":"assistant","content":data["reply"]})
                a=data.get("action")
                if a:
                    if a["kind"]=="remember_rule":self.pending_rule=a["value"];self.status.setText("Suggested preference: "+a["value"])
                    else:
                        index=self.operation.findData(a["kind"])
                        if index>=0:self.operation.setCurrentIndex(index);self.value.setCurrentText(a["value"])
                        self.status.setText("Edit proposed — review the operation, then select Preview.")
                else:self.status.setText("No operation proposed.")
            else:
                if self.cancel.is_set():self.status.setText("Cancelled; artwork unchanged.")
                else:
                    try:
                        self.session.propose(*data);self.status.setText("Compare before and after. Keep or discard this preview.")
                    except Exception as e:self.status.setText(str(e))
            self.refresh()
    def inspect_detail(self):
        mask=edits.rect_mask(self.session.current.size,self.selected,self.protected)
        box=mask.getbbox() or (0,0,*self.session.current.size)
        before=self.session.current;after=self.session.pending[0] if self.session.pending else before
        d=QDialog(self);d.setWindowTitle("Enlarged comparison · selected detail");d.resize(1000,640)
        outer=QVBoxLayout(d);area=QScrollArea();area.setWidgetResizable(True);outer.addWidget(area)
        content=QWidget();area.setWidget(content);row=QHBoxLayout(content)
        images=[("Before",before.crop(box)),("After",after.crop(box))]
        if self.source is not None:images.append(("Source photo",self.source.resize(before.size,Image.Resampling.LANCZOS).crop(box)))
        for title,im in images:
            col=QVBoxLayout();row.addLayout(col);label(col,title)
            pic=QLabel();ratio=550/max(im.size)
            pic.setPixmap(pix(im.resize(tuple(max(1,round(x*ratio)) for x in im.size),Image.Resampling.NEAREST if title!="Source photo" else Image.Resampling.LANCZOS)))
            col.addWidget(pic)
        button(outer,"Close comparison",d.accept);d.exec();d.deleteLater()
    def ask(self):
        text=self.input.toPlainText().strip()
        if not text:return
        try:
            self.prefs=brain.settings();self.prefs.update(model=self.model.currentText(),persona=self.persona.currentText());brain.save_settings(self.prefs)
        except Exception as e:return warn(self,e)
        self.pending_rule=None;self.chat.appendPlainText("You: "+text);self.input.clear()
        mask=edits.rect_mask(self.session.current.size,self.selected,self.protected)
        ctx={"actions":edits.actions(self.source is not None,bool(mask.getbbox())),"proof_size":self.session.current.size,
             "selected":self.selected[-15:],"protected":self.protected[-15:],"source_verified":self.source is not None}
        images=[]
        if self.images.isChecked() and self.model.currentText()=="gemma3:4b":
            box=mask.getbbox() or (0,0,*self.session.current.size)
            if self.source is not None:images.append(("aligned photo crop",self.source.resize(self.session.current.size,Image.Resampling.LANCZOS).crop(box)))
            images.append(("current proof crop",self.session.current.crop(box)))
        history=list(self.history);self.history.append({"role":"user","content":text})
        prefs=dict(self.prefs);self.status.setText("Alphonse is thinking locally… CPU chat may take a while.")
        self.start_job("chat",lambda:brain.ask(text,prefs["model"],prefs["persona"],ctx,history,images,ROOT/"backstage",prefs=prefs))
        self.last_instruction=text
    def preview_edit(self):
        try:
            kind=self.operation.currentData();value=self.value.currentText()
            mask=edits.rect_mask(self.session.current.size,self.selected,self.protected)
            if not mask.getbbox():raise ValueError("No editable pixels remain. Adjust your selection.")
            base=self.session.current.copy();source=self.source
            if kind in edits.GPU:
                if not yes(self,"Run one local GPU redraw?","Only the selected, unprotected pixels can be replaced. The redraw may misinterpret detail or lettering. Continue?"):return
            seed=self.host.seed.value();threshold=self.host.threshold.value()
            meta={"operation":kind,"value":value,"instruction":getattr(self,"last_instruction",""),"selected":list(self.selected),"protected":list(self.protected),
                  "seed":seed,"threshold":threshold,"model":self.model.currentText()}
            def work():
                if kind in edits.CPU:return edits.cpu(base,mask,kind,value,source,self.cancel.is_set),mask,meta
                im,active,extra=edits.regenerate(ROOT,self.session.directory,base,source,mask,kind,value,seed,threshold,
                    lambda m:self.events.put(("progress","edit",m)),self.cancel.is_set)
                return im,active,{**meta,**extra}
            self.status.setText("Preparing a separate preview…");self.start_job("edit",work)
        except Exception as e:warn(self,e)
    def keep_edit(self):
        try:
            self.session.keep();self.status.setText("Edit kept locally. Studio remains unchanged.");self.refresh()
        except Exception as e:warn(self,e)
    def discard_edit(self):self.session.discard();self.status.setText("Preview discarded.");self.refresh()
    def undo_edit(self):self.session.undo();self.status.setText("Undid last kept edit.");self.refresh()
    def redo_edit(self):self.session.redo();self.status.setText("Restored last undone edit.");self.refresh()
    def stop_job(self):self.cancel.set();self.status.setText("Cancellation requested. Waiting for the local worker…")
    def edit_rules(self):
        p=brain.settings()
        text,ok=QInputDialog.getMultiLineText(self,"Artistic preferences","One rule per line. Saved locally, not model training.","\n".join(p["rules"]))
        if ok:
            try:
                p.update(model=self.model.currentText(),persona=self.persona.currentText(),rules=[x.strip() for x in text.splitlines() if x.strip()])
                brain.save_settings(p);self.prefs=p;self.status.setText("Local artistic preferences saved.")
            except Exception as e:warn(self,e)
    def keep_rule(self):
        if self.pending_rule and yes(self,"Remember artistic rule?",self.pending_rule):
            try:brain.remember(self.pending_rule);self.pending_rule=None;self.status.setText("Rule saved locally.");self.sync()
            except Exception as e:warn(self,e)
    def export(self):
        f,_=QFileDialog.getSaveFileName(self,"Save approved stencil",str(Path.home()/"Interactive-Artist.png"),"PNG (*.png)")
        if f:
            try:self.session.current.save(f if f.lower().endswith(".png") else f+".png","PNG")
            except Exception as e:warn(self,e)
    def apply_studio(self):
        if self.busy or self.session.pending or brain.fingerprint(self.session.current)==self.origin:return
        if not yes(self,"Use approved stencil?","Replace Studio's working stencil with your kept edits? The original Icon Gold take will stay unchanged."):return
        try:
            from ..icon_live.core import commit
            if brain.fingerprint(self.host.candidate())!=self.origin:raise ValueError("Icon Gold proof changed. Export PNG instead.")
            commit(self.host.studio,self.session.current,self.host.source_hash,self.host.stencil_hash)
            self.committed=True;self.accept()
        except Exception as e:warn(self,e)
    def can_close(self):
        if self.busy:self.status.setText("Wait for the local job to finish or cancel the edit.");return False
        if self.session.pending is not None:return yes(self,"Discard preview?","Close without keeping the pending preview?")
        if brain.fingerprint(self.session.current)!=self.origin and not self.committed:
            return yes(self,"Close editing session?","Kept revisions remain on disk. Export or apply first if desired. Close now?")
        return True
    def reject(self):
        if self.can_close():super().reject()
    def closeEvent(self,event):
        if self.can_close():event.accept()
        else:event.ignore()

def attach(host):
    # Reuse existing Alphonse menu when Director28 is installed.
    menu=next((a.menu() for a in host.menu26.actions() if a.text().replace("&","")=="Alphonse" and a.menu()),None)
    if menu is None:menu=host.menu26.addMenu("Alphonse")
    action=menu.addAction("Interactive Artist · 28…")
    def launch():
        if host.work is not None:return warn(host,"Wait for the current stencil generation.")
        try:
            if not host.binary.isChecked():raise ValueError("Select Pure black & white proof first.")
            dialog=Artist(host);dialog.exec()
            if dialog.committed:host.accept()
            dialog.deleteLater()
        except Exception as e:warn(host,e)
    action.triggered.connect(launch)
    if hasattr(host,"tools27"):host.tools27.append((action,True))
