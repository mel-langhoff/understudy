"""Icon Gold 10.0. Background work uses the existing Understudy worker."""
import queue
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QRect
from PySide6.QtGui import QPainter,QPen,QColor
from PySide6.QtWidgets import (QDialog,QWidget,QHBoxLayout,QVBoxLayout,QPushButton,
    QLabel,QComboBox,QSpinBox,QMessageBox,QScrollArea,QCheckBox)
from ..ui import pix
from .dialog import IconDialog as Base, ROOT
from . import detail10 as core
from .engine import proof
from PIL import Image

def button(row,text,fn):
    b=QPushButton(text);row.addWidget(b);b.clicked.connect(fn);return b

class Canvas(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.pm=None;self.a=None;self.b=None
        self.setMinimumSize(220,210)
    def show_image(self,image):
        self.pm=pix(image);self.update()
    def bounds(self):
        size=self.pm.size().scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio)
        return QRect((self.width()-size.width())//2,(self.height()-size.height())//2,size.width(),size.height())
    def point(self,event):
        r=self.bounds();p=event.position()
        return tuple(max(0,min(n-1,int((v-o)*n/max(1,k)))) for v,o,k,n in
            [(p.x(),r.x(),r.width(),self.pm.width()),(p.y(),r.y(),r.height(),self.pm.height())])
    def paintEvent(self,event):
        if self.pm is None:return
        p=QPainter(self);r=self.bounds();p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform);p.drawPixmap(r,self.pm)
        if self.a and self.b and self.owner.detail is None:
            p.setPen(QPen(QColor('#f32988'),3))
            x,y=self.a;u,v=self.b
            p.drawRect(QRect(round(r.x()+min(x,u)*r.width()/self.pm.width()),round(r.y()+min(y,v)*r.height()/self.pm.height()),round(abs(x-u)*r.width()/self.pm.width()),round(abs(y-v)*r.height()/self.pm.height())))
        p.end()
    def mousePressEvent(self,e):
        if self.owner.work or not self.pm or not self.bounds().contains(e.position().toPoint()):return
        self.a=self.b=self.point(e)
        if self.owner.detail is not None:
            self.owner.history=(self.owner.history+[self.owner.mask.copy()])[-25:]
            self.owner.stroke(self.a,self.a)
        self.update()
    def mouseMoveEvent(self,e):
        if self.owner.work or not self.a or not e.buttons():return
        old=self.b;self.b=self.point(e)
        if self.owner.detail is not None:self.owner.stroke(old,self.b)
        self.update()
    def mouseReleaseEvent(self,e):
        if not self.a or self.owner.work:return
        if self.owner.detail is None:
            self.b=self.point(e);x,y=self.a;u,v=self.b
            self.owner.pick((min(x,u),min(y,v),max(x,u)+1,max(y,v)+1))
        else:self.a=self.b=None

class Detail(QDialog):
    def __init__(self,host):
        super().__init__(host);self.host=host;self.base=host.raw.copy();self.folder=Path(host.record['folder'])
        self.photo=core.rgb(self.folder/'prepared.png')
        self.original=self.photo
        framing=host.record.get('framing',{})
        if framing.get('status')=='applied':
            from PIL import ImageOps
            src=core.rgb(self.folder/'source.png')
            if list(src.size)==framing.get('source_size'):
                crop=ImageOps.expand(src.crop(tuple(framing['crop_box'])),border=framing['padding'],fill='white')
                if crop.size==self.photo.size:self.original=crop
        else:
            src=core.rgb(self.folder/'source.png')
            if src.size==self.photo.size:self.original=src
        self.hand=False;self.detail=self.work=self.box=None;self.history=[];self.cancelled=False
        self.setWindowTitle('Icon Gold 27.0 · Refine / draw');self.resize(1040,700)
        layout=QVBoxLayout(self)
        self.message=QLabel('Choose a detected face or drag a box around a face on the right.');self.message.setWordWrap(True);layout.addWidget(self.message)
        row=QHBoxLayout();layout.addLayout(row)
        self.faces=QComboBox();self.faces.addItem('Draw a box')
        pairs=host.record.get('likeness',{}).get('before_proposals',{}).get('pairs',[])
        for pair in pairs:
            x,y,w,h=pair['source']
            self.faces.addItem('Face '+str(pair['source_index']+1),(x,y,x+w,y+h))
        row.addWidget(self.faces);self.faces.currentIndexChanged.connect(self.choose)
        self.go=button(row,'Redraw face · 1 GPU pass',self.start);self.go.setEnabled(False)
        self.manual=button(row,'Ink & erase · offline',self.hand_edit);self.manual.setEnabled(False)
        self.stop=button(row,'Cancel job',self.stop_job);self.stop.setEnabled(False)
        from PySide6.QtWidgets import QProgressBar
        self.drawbar=QProgressBar()
        self.drawbar.setRange(0,100);self.drawbar.setFormat("Face redraw · %p%")
        self.drawbar.setTextVisible(True);self.drawbar.hide();layout.addWidget(self.drawbar)
        self.controls=QWidget();tools=QHBoxLayout(self.controls);tools.setContentsMargins(0,0,0,0)
        self.view=QComboBox();self.view.addItems(['Painted result','New drawing','Before','Paint mask']);tools.addWidget(self.view)
        self.view.currentIndexChanged.connect(self.refresh)
        self.erase=QCheckBox('Erase');tools.addWidget(self.erase)
        def spin(label,lo,hi,value):
            tools.addWidget(QLabel(label));s=QSpinBox();s.setRange(lo,hi);s.setValue(value);tools.addWidget(s);s.valueChanged.connect(self.refresh);return s
        self.radius=spin('Brush',1,120,12);self.dx=spin('X',-200,200,0);self.dy=spin('Y',-200,200,0);self.zoom=spin('Size %',65,145,100)
        layout.addWidget(self.controls);self.controls.hide()
        images=QHBoxLayout();layout.addLayout(images,1)
        self.left=Canvas(self);self.left.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.right=Canvas(self)
        for title,canvas in [('Photo reference',self.left),('Stencil · drag here',self.right)]:
            col=QVBoxLayout();images.addLayout(col,1);col.addWidget(QLabel(title));col.addWidget(canvas,1)
        self.left.show_image(self.photo);self.right.show_image(self.base)
        bottom=QHBoxLayout();layout.addLayout(bottom)
        self.undo=button(bottom,'Undo stroke',self.back);self.clear=button(bottom,'Clear mask',self.reset)
        self.keep=button(bottom,'Keep painted areas',self.commit);button(bottom,'Discard',self.reject)
        for b in (self.undo,self.clear,self.keep):b.setEnabled(False)
        from .help15 import bind
        bind(self)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll)
    def choose(self,index):
        if index:self.pick(self.faces.currentData())
        else:
            self.box=None;self.go.setEnabled(False);self.manual.setEnabled(False);self.right.a=self.right.b=None;self.right.update();self.left.show_image(self.photo)
    def pick(self,rect):
        try:self.box=core.crop_box(rect,self.base.size)
        except ValueError as e:
            self.box=None;self.message.setText(str(e));self.go.setEnabled(False);self.manual.setEnabled(False);return
        self.right.a=self.box[:2];self.right.b=self.box[2:];self.right.update()
        self.crop=core.sample(self.original,self.box,self.base.size);self.left.show_image(self.crop)
        self.message.setText('Check the photo crop on the left. Drag again on the right to adjust it.')
        self.go.setEnabled(True);self.manual.setEnabled(True)
    def hand_edit(self):
        if self.work or self.box is None:return
        self.hand=True;self.old=self.base.crop(self.box);self.detail=self.old.copy();self.mask=self.old.copy()
        self.right.a=self.right.b=None
        self.faces.hide();self.go.hide();self.manual.hide();self.stop.hide()
        for n in range(self.controls.layout().count()):
            item=self.controls.layout().itemAt(n).widget()
            if item is self.dx or n>=4:item.hide()
        self.radius.setValue(2)
        self.view.blockSignals(True);self.view.clear();self.view.addItems(['Edited','Before']);self.view.blockSignals(False)
        self.keep.setText('Keep hand edits');self.clear.setText('Reset edits')
        self.message.setText('Draw with black ink on the right. Check Erase for white. Before shows the untouched crop.')
        self.controls.show();self.refresh()
    def start(self):
        if self.work or not self.box or self.detail is not None:return
        from ...babies57.jobs import Work
        h=self.host;args=(ROOT,self.folder,self.crop,h.seed.value(),h.strength.value(),h.cfg.value(),h.guidance.isChecked() and not h.subject18.currentData())
        six=h.six.isChecked() and not h.subject18.currentData()
        self.cancelled=False;self.work=Work(lambda emit,cancel:core.redraw(*args,emit,cancel,all_six=six))
        self.manual.setEnabled(False);self.faces.setEnabled(False);self.stop.setEnabled(True);self.go.setEnabled(False)
        self.drawbar.setValue(1);self.drawbar.show()
        self.work.start();self.timer.start(100);self.message.setText('Preparing the selected face…')
    def stop_job(self):
        if self.work:self.cancelled=True;self.work.cancel();self.stop.setEnabled(False);self.message.setText('Waiting for cancellation…')
    def reject(self):
        if self.work:self.stop_job()
        else:super().reject()
    def closeEvent(self,e):
        if self.work:self.stop_job();e.ignore()
        else:super().closeEvent(e)
    def poll(self):
        while self.work:
            try:event=self.work.events.get_nowait()
            except queue.Empty:return
            if event[0]=='progress':
                msg,n,total=event[1]
                self.message.setText(msg)
                if total:self.drawbar.setValue(max(self.drawbar.value(),min(99,100*n//total)))
                continue
            _,data,error=event;self.timer.stop();self.work.join();self.work=None;self.stop.setEnabled(False)
            self.drawbar.setValue(0 if error or self.cancelled else 100)
            if error or self.cancelled:
                self.message.setText('Original kept. '+(error or 'Cancelled').splitlines()[0][:200]);self.go.setEnabled(True);self.faces.setEnabled(True);self.manual.setEnabled(True);return
            self.detail,self.job=data;self.right.a=self.right.b=None
            self.old=self.base.crop(self.box);self.mask=Image.new('L',self.old.size)
            self.manual.hide();self.controls.show();self.faces.hide();self.go.hide();self.stop.hide()
            self.message.setText('Align the drawing with X, Y and Size. Paint over the eyes or smile on the right to reveal just those areas. Undo or erase as needed.')
            self.view.setCurrentIndex(1);self.refresh()
    def params(self):return (self.dx.value(),self.dy.value(),self.zoom.value())
    def refresh(self,*args):
        if self.detail is None:return
        if self.hand:
            im=self.mask if self.view.currentIndex()==0 else self.old
            self.right.show_image(im if not self.host.binary.isChecked() else proof(im,self.host.threshold.value()))
            dirty=bool(core.ImageChops.difference(self.old,self.mask).getbbox())
            self.keep.setEnabled(dirty);self.undo.setEnabled(bool(self.history));self.clear.setEnabled(dirty)
            return
        patch=core.position(self.detail,self.mask.width,*self.params())
        current=core.blend(self.old,patch,self.mask)
        mode=self.view.currentIndex()
        im=[current,patch,self.old,self.mask.convert('RGB')][mode]
        if self.host.binary.isChecked() and mode!=3:im=proof(im,self.host.threshold.value())
        self.right.show_image(im)
        self.keep.setEnabled(bool(self.mask.getbbox()));self.undo.setEnabled(bool(self.history));self.clear.setEnabled(bool(self.mask.getbbox()))
    def stroke(self,a,b):
        if self.hand:
            pen=core.ImageDraw.Draw(self.mask);r=self.radius.value();color="white" if self.erase.isChecked() else "black"
            pen.line([a,b],fill=color,width=2*r+1)
            for x,y in (a,b):pen.ellipse((x-r,y-r,x+r,y+r),fill=color)
        else:core.paint(self.mask,a,b,self.radius.value(),self.erase.isChecked())
        self.view.setCurrentIndex(0);self.refresh()
    def back(self):
        if self.history:self.mask=self.history.pop();self.refresh()
    def reset(self):
        self.history=(self.history+[self.mask.copy()])[-25:];self.mask=self.old.copy() if self.hand else Image.new('L',self.old.size);self.refresh()
    def commit(self):
        try:
            if self.hand:image,dest=core.manual_revision(self.folder,self.base,self.box,self.mask)
            else:image,dest=core.revision(self.folder,self.base,self.box,self.detail,self.mask,self.params(),self.job)
            self.host.change_detail(image,dest);self.accept()
        except Exception as e:QMessageBox.warning(self,'Detail',str(e))

class IconDialog(Base):
    def __init__(self,studio,source):
        super().__init__(studio,source)
        self.setWindowTitle('Icon Gold 27.0 · Stencil Studio')
        self.revisions=[];self.active_record=None
        self.setMinimumSize(0,0)
        outer=self.layout()
        row=QHBoxLayout();outer.insertLayout(0,row)
        self.resume10=button(row,'Reopen matching take',self.resume)
        self.refine10=button(row,'Refine / draw…',self.refine)
        self.face19=button(row,'Facial likeness…',self.refine19)
        self.face19.setToolTip('Redraw one original face crop, propose feature masks and retain high-resolution print detail.')
        self.fit14=button(row,'Fit expression (CPU)',self.fit_expression)
        self.archive=button(row,'Revisions…',self.reopen_revision)
        self.undo10=button(row,'Undo refinement',self.undo_detail)
        self.bypass.toggled.connect(self.sync10)
        self.bypass.setText("Compare with original generation")
        self.setSizeGripEnabled(True)
        self.progress.setRange(0,100)
        self.progress.setTextVisible(True)
        self.progress.setFormat("%p%")
        self.progress.setMinimumHeight(22)
        self.progress.setToolTip("Overall progress uses stage weights. Drawing steps come directly from ComfyUI.")
        self.setWindowTitle("Icon Gold 27.0 · Stencil Studio")
        from .subjects18 import attach
        attach(self,outer)
        from .crop24_ui import attach as attach_crop
        attach_crop(self,outer)
        from .face19_ui import preset
        self.preset19=QPushButton('Gold portrait settings')
        self.preset19.setToolTip('768px · CFG 1.5 · denoise 0.88 · strength 1.0 · 20 steps · Intelligent ink. Keeps your framing choice.')
        self.preset19.clicked.connect(lambda: preset(self))
        outer.insertWidget(1,self.preset19)
        self.compare17=QPushButton('Preview all ink finishes · CPU')
        self.compare17.setToolTip('Generate a thumbnail gallery of every ink finish using the current illustration and threshold. Uses no GPU job.')
        self.compare17.clicked.connect(self.compare_finishes)
        outer.insertWidget(1,self.compare17)
        self.percent16=QLabel("Overall · 0%")
        def show_progress(*_):
            stage=self.status.text().splitlines()[0][:100] if self.status.text() else ""
            value=max(0,self.progress.value())
            extra="   ·   "+stage if 0<value<100 else ""
            self.percent16.setText(f"Overall · {value}%"+extra)
        self.progress.valueChanged.connect(show_progress)
        self.timer.timeout.connect(show_progress)
        self.percent16.setWordWrap(True)
        outer.insertWidget(1,self.percent16)
        outer.insertWidget(2,self.progress)
        from .mask25_ui import attach as attach_mask
        attach_mask(self,outer)
        self.status.setText('Use Edit background · Find edges before generating, or reopen a matching take.')
        self.lock_faces.toggled.connect(self.auto_detail.setEnabled)
        self.auto_detail.setEnabled(self.lock_faces.isChecked())
        self.sync10()
        from .layout26 import rebuild
        rebuild(self)
        from .studio26 import restore
        restore(self)
        area=self.screen().availableGeometry()
        self.resize(min(1120,area.width()-32),min(890,area.height()-75))
    def poll(self):
        previous=self.record
        super().poll()
        if self.work is None and self.record is not None and self.record is not previous:
            warning=self.record.get("portrait29_review",{}).get("warning")
            if warning:self.status.setText(self.status.text()+" | "+warning)
            check=self.record.get("mouth_check",{})
            ink=self.record.get("ink26",{}) or self.record.get("ink23",{}) or self.record.get("ink22",{})
            if ink:
                mode=ink.get("mode","Intelligent ink")
                label=f"{mode} · {ink['mapped_faces']} mapped faces" if ink['mapped_faces'] else f"{mode} · contour fallback"
                self.status.setText(self.status.text()+" | "+label)
            if check.get("status")=="review":
                self.status.setText(self.status.text()+" | Mouth opening may differ from original. Review using Facial likeness.")
    def compare_finishes(self):
        if self.work:
            QMessageBox.information(self,'Preview all ink finishes','A generation is still running. Wait for it to finish or cancel it, then open the gallery.')
            return
        try:
            from .compare17 import Compare
            from .access201 import select_source
            selected=select_source(ROOT,self.source,self.raw,self.original_take,self.record,self.bypass.isChecked(),int(self.edge.currentText()))
            dlg=Compare(self,selected)
            from .layout26 import scroll_dialog
            scroll_dialog(dlg);dlg.exec();dlg.deleteLater()
        except Exception as exc:
            QMessageBox.warning(self,'Preview all ink finishes',str(exc))
    def sync10(self,*args):
        if not hasattr(self,'resume10'):return
        ready=self.work is None
        if hasattr(self,'compare17'):
            self.compare17.setEnabled(True)
            self.compare17.setToolTip('Preview all finishes. Opens the current or matching saved illustration; if none exists, previews the original photograph. CPU only.')
        self.resume10.setEnabled(ready);self.archive.setEnabled(ready and self.record is not None)
        self.refine10.setEnabled(ready and self.raw is not None and not self.bypass.isChecked())
        if hasattr(self,'face19'):
            self.face19.setEnabled(ready and self.raw is not None and self.record is not None and not self.bypass.isChecked())
        if hasattr(self,'preset19'):self.preset19.setEnabled(ready)
        if hasattr(self,'fidelity26'):self.fidelity26.setEnabled(ready)
        self.fit14.setEnabled(ready and self.record is not None and self.raw is not None and not self.bypass.isChecked())
        self.undo10.setEnabled(ready and bool(self.revisions))
        if hasattr(self,"summary27"):
            from .ui27 import sync
            sync(self)
    def busy(self,v):
        super().busy(v)
        self.auto_detail.setEnabled(not v and self.lock_faces.isChecked())
        if hasattr(self,"subject18"):
            from .subjects18 import sync
            sync(self,v)
        from .crop24_ui import sync as sync_crop
        sync_crop(self,v)
        from .mask25_ui import sync as sync_mask
        sync_mask(self,v)
        if not v and self.record is not self.active_record:
            self.active_record=self.record;self.revisions=[]
        self.sync10()
    def resume(self):
        if self.work:return
        if self.raw is not None and QMessageBox.question(self,'Reopen take','Replace this preview with the latest matching saved take?')!=QMessageBox.StandardButton.Yes:return
        try:
            r,raw=core.matching(ROOT,self.source)
            self.load_take(r,raw)
        except Exception as e:QMessageBox.warning(self,'Reopen take',str(e))
    def load_take(self,r,raw):
        folder=Path(r['folder']);prep=core.rgb(folder/'prepared.png')
        initial=core.rgb(r['initial_raw']) if r['raw']!=r['initial_raw'] else None
        self.record=r;self.raw=raw;self.original_take=initial;self.revisions=[];self.active_record=r
        self.last_folder=folder;self.folder_btn.setEnabled(True)
        self.bypass.setChecked(False);self.left.set_image(prep);self.busy(False);self.refresh()
        self.status.setText('Reopened '+folder.name+' · choose Refine / draw or Revisions.')
    def reopen_revision(self):
        from PySide6.QtWidgets import QInputDialog
        from datetime import datetime
        try:
            folder=Path(self.record['folder']);files=core.revisions(folder)
            if not files:raise ValueError("No saved edits for this take yet.")
            names=[datetime.fromtimestamp(f.stat().st_mtime).strftime("%b %d  %H:%M:%S")+"   "+f.parent.name for f in files]
            name,ok=QInputDialog.getItem(self,'Reopen revision','Saved edits, newest first',names,0,False)
            if not ok:return
            r,im=core.read_revision(folder,files[names.index(name)],self.raw.size)
            self.revisions.append((self.raw,self.record));self.record=r;self.active_record=r;self.raw=im
            if self.original_take is None:self.original_take=core.rgb(r['initial_raw'])
            self.bypass.setEnabled(True);self.bypass.setChecked(False);self.last_folder=Path(r['detail_revision'])
            self.refresh();self.sync10();self.status.setText("Revision reopened. Undo refinement returns to the previous preview.")
        except Exception as exc:QMessageBox.information(self,'Saved edits',str(exc))
    def fit_expression(self):
        from .fit14 import Fit
        try:
            modal=Fit(self)
            from .layout26 import scroll_dialog
            scroll_dialog(modal);modal.exec();modal.deleteLater()
        except Exception as e:QMessageBox.information(self,'Fit expression',str(e))
    def candidate(self):
        result=super().candidate()
        if self.binary.isChecked() and not self.bypass.isChecked() and self.record and self.record.get('face19_layers'):
            from .face19 import print_layers
            result=print_layers(result,self.raw,self.record,self.threshold.value())
        return result
    def refine19(self):
        if self.work or self.raw is None or self.bypass.isChecked():return
        try:
            from .face19_ui import LikenessDetail
            modal=LikenessDetail(self)
            from .layout26 import scroll_dialog
            scroll_dialog(modal);modal.exec();modal.deleteLater()
        except Exception as exc:QMessageBox.warning(self,'Facial likeness',str(exc))
    def refine(self):
        if self.work or self.raw is None or self.bypass.isChecked():return
        try:
            modal=Detail(self)
            from .layout26 import scroll_dialog
            scroll_dialog(modal);modal.exec();modal.deleteLater()
        except Exception as e:QMessageBox.warning(self,'Refine face',str(e))
    def change_detail(self,image,dest):
        previous=self.raw;prior=self.record
        record=dict(prior,raw=str(dest/'selected.png'),version='27.0',detail_revision=str(dest),likeness_review_required=True)
        if (dest/'face19.json').is_file():
            record['face19_layers']=list(prior.get('face19_layers',[]))+[str(dest)]
        self.raw=image;self.record=record
        try:
            binary=self.candidate();binary.save(dest/'preview.png')
            record['detail_preview']=str(dest/'preview.png')
            record['detail_threshold']=self.threshold.value()
            record['detail_binary']=self.binary.isChecked()
            if hasattr(self,'ink_mode'):record['detail_ink_mode']=self.ink_mode.currentText()
            if hasattr(self,'face_detail23'):record['detail_face_preservation']=self.face_detail23.value()
            (dest/'revision.json').write_text(core.json.dumps(record,indent=2),'utf8')
        except Exception:
            self.raw=previous;self.record=prior;raise
        if self.original_take is None:self.original_take=previous.copy()
        self.bypass.setEnabled(True)
        self.revisions.append((previous,prior));self.active_record=record
        self.last_folder=dest;self.refresh();self.sync10()
        self.status.setText('Painted detail kept in preview. Check the full stencil, then Save PNG or Use in Studio.')
    def undo_detail(self):
        if not self.revisions or self.work:return
        self.raw,self.record=self.revisions.pop();self.active_record=self.record
        self.last_folder=Path(self.record.get('detail_revision',self.record['folder']))
        self.bypass.setChecked(False);self.refresh();self.sync10()
        self.status.setText('Previous stencil restored in preview.')
