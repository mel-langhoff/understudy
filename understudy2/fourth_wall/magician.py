"""Interactive review of predicted pane assignments."""
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt,QThread,Signal,QRectF,QSettings
from PySide6.QtWidgets import (QDialog,QLabel,QPushButton,QComboBox,QVBoxLayout,QHBoxLayout,
    QWidget,QSpinBox,QProgressBar,QFormLayout,QCheckBox,QMessageBox,QFileDialog)
from PySide6.QtGui import QImage,QPainter,QColor,QPen
from .separation import process,matched_stencil
from .backstage import render
from . import tutor,layouts,artist


class Job(QThread):
    progress=Signal(int,str)
    ready=Signal(object)
    failed=Signal(str)

    def __init__(self,opts,parent):
        super().__init__(parent)
        self.opts=opts

    def report(self,n,label):
        if self.isInterruptionRequested():
            raise InterruptedError('Cancelled. An active ComfyUI job may still finish.')
        self.progress.emit(n,label)

    def run(self):
        try:
            opts=self.opts.copy()
            balance=opts.pop('balance')
            learn=opts.pop('learn')
            result=process(**opts,report=self.report)
            self.report(97,"Planning four pane arrangements")
            result=layouts.alternatives(result,balance,learn)+[artist.build(result,learn=learn)]
            self.report(100,'Ready')
            self.ready.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


def colors(n):
    return np.array([QColor.fromHsv(round(295*i/max(1,n-1)),185,218).getRgb()[:3] for i in range(n)],dtype='uint8')


class Review(QWidget):
    def __init__(self,dialog):
        super().__init__()
        self.dialog=dialog
        self.setMinimumSize(320,320)
        self.image=None
        self.rect_img=QRectF()
        self.drag_start=None
        self.drag_end=None
        self.setCursor(Qt.CursorShape.CrossCursor)

    def update_image(self):
        parent=self.dialog
        r=parent.result_map
        if r is None:
            return
        mode=parent.view.currentText()
        if mode=='Photo':
            array=r.rgb
        elif mode=='Depth':
            array=np.repeat((255*r.depth).astype('uint8')[:,:,None],3,axis=2)
        elif mode=='Pane map':
            array=colors(r.count)[r.owners]
            array=np.uint8(array*.38+r.rgb*.62)
            array[r.ink]=[18,18,26]
        else:
            array=np.full_like(r.rgb,255)
            if mode=='Before cleanup':
                array[getattr(r,'original_ink',r.ink)]=0
            elif mode=='All ink':
                array[r.ink]=[12,20,26]
            elif mode=='Selected pane':
                array[r.ink & (r.owners==parent.target.currentIndex())]=0
            else:
                array[r.ink]=colors(r.count)[r.owners[r.ink]]
        if mode!='Photo' and getattr(r,'locked',None) is not None and parent.show_locks.isChecked():
            array=array.copy()
            array[r.locked & r.ink]=[255,35,160]
        h,w=array.shape[:2]
        self.image=QImage(array.tobytes(),w,h,3*w,QImage.Format.Format_RGB888).copy()
        self.update()

    def paintEvent(self,event):
        with QPainter(self) as q:
            q.fillRect(self.rect(),QColor('#080e15'))
            if self.image is None:
                q.setPen(QColor('#acc5d3'))
                q.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'Choose one photograph, then click Separate.')
                return
            q.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            w,h=self.image.width(),self.image.height()
            scale=min((self.width()-12)/w,(self.height()-12)/h)
            self.rect_img=QRectF((self.width()-w*scale)/2,(self.height()-h*scale)/2,w*scale,h*scale)
            q.drawImage(self.rect_img,self.image)
            face=getattr(self.dialog.result_map,'face_box',None)
            if face and self.dialog.view.currentText()=='Photo':
                x,y,fw,fh=face
                q.setPen(QPen(QColor('#ffdf8b'),2))
                q.drawRect(QRectF(self.rect_img.left()+x*scale,self.rect_img.top()+y*scale,fw*scale,fh*scale))
            if self.drag_start is not None and self.drag_end is not None:
                q.setPen(QPen(QColor('#ffdf8b'),2))
                q.drawRect(QRectF(self.drag_start,self.drag_end).normalized().intersected(self.rect_img))

    def pixel(self,p):
        box=self.rect_img
        w,h=self.image.width(),self.image.height()
        x=max(0,min(w-1,int((p.x()-box.left())/box.width()*w)))
        y=max(0,min(h-1,int((p.y()-box.top())/box.height()*h)))
        return y,x

    def mousePressEvent(self,event):
        p=event.position()
        if self.image is None or self.rect_img.isEmpty() or not self.rect_img.contains(p):
            return
        if self.dialog.move.isChecked() and self.dialog.selection.currentIndex()>0:
            self.drag_start=p
            self.drag_end=p
            self.update()
        else:
            self.dialog.assign(*self.pixel(p))

    def mouseMoveEvent(self,event):
        if self.drag_start is not None:
            self.drag_end=event.position()
            self.update()

    def mouseReleaseEvent(self,event):
        if self.drag_start is not None:
            start,end=self.pixel(self.drag_start),self.pixel(event.position())
            self.drag_start=self.drag_end=None
            self.dialog.assign_box(start,end)
            self.update()


class Magician(QDialog):
    def __init__(self,scene,parent=None):
        super().__init__(parent)
        self.setWindowTitle('The Magician   /   Photo to panes')
        self.resize(1060,760)
        self.job=None
        self.scene_template=scene
        self.result_map=None
        self.history=[]
        self.candidates=[]
        self.histories=[]
        self.path=None
        root=QHBoxLayout(self)
        stage=QVBoxLayout()
        root.addLayout(stage,1)
        self.view=QComboBox()
        self.view.addItems(['Ink by pane','All ink','Before cleanup','Photo','Depth','Pane map','Selected pane'])
        stage.addWidget(self.view)
        self.arrangement=QComboBox()
        self.arrangement.addItems([*layouts.NAMES,"The Artist"])
        self.arrangement.setEnabled(False)
        self.arrangement.currentIndexChanged.connect(self.switch_layout)
        alternatives_row=QHBoxLayout()
        stage.addLayout(alternatives_row)
        alternatives_row.addWidget(self.arrangement,1)
        self.compare=QPushButton('Compare layouts…')
        self.compare.setEnabled(False)
        self.compare.clicked.connect(lambda:layouts.compare_dialog(self))
        alternatives_row.addWidget(self.compare)
        self.quality=QLabel('Generate a photo to compare layouts.')
        self.quality.setWordWrap(True)
        stage.addWidget(self.quality)
        self.review=Review(self)
        self.view.currentIndexChanged.connect(self.review.update_image)
        stage.addWidget(self.review,1)
        self.info=QLabel('Depth shows near surfaces in white. Pane 01 is at the front.')
        self.info.setWordWrap(True)
        stage.addWidget(self.info)
        side=QWidget()
        side.setFixedWidth(315)
        from PySide6.QtWidgets import QScrollArea
        scroll=QScrollArea()
        scroll.setFixedWidth(342)
        scroll.setWidgetResizable(True)
        scroll.setWidget(side)
        root.addWidget(scroll)
        right=QVBoxLayout(side)
        self.settings=QWidget()
        right.addWidget(self.settings)
        form=QFormLayout(self.settings)
        form.setContentsMargins(0,0,0,0)
        choose=QPushButton('Choose photograph…')
        choose.clicked.connect(self.choose)
        form.addRow(choose)
        self.file=QLabel('No photo selected')
        self.file.setWordWrap(True)
        form.addRow(self.file)
        self.count=QSpinBox()
        self.count.setRange(1,24)
        self.count.setValue(len(scene.panes))
        form.addRow('Panes',self.count)
        self.method=QComboBox()
        self.method.addItems(['Objects + depth','Depth only'])
        form.addRow('AI mode',self.method)
        self.style=QComboBox()
        self.style.addItems(['Local contours','Backstage FLUX','Matching stencil file…'])
        form.addRow('Linework',self.style)
        self.detail=QComboBox()
        self.detail.addItems(['Fine','Balanced','Simple'])
        self.detail.setCurrentIndex(1)
        self.style.currentIndexChanged.connect(lambda i:self.detail.setEnabled(i==0))
        form.addRow('Detail',self.detail)
        self.preset=QComboBox()
        self.preset.addItems(['Custom',*layouts.PRESETS])
        self.preset.currentTextChanged.connect(self.apply_preset)
        form.addRow('Preset',self.preset)
        self.remove_background=QCheckBox('Remove background')
        self.background_settings=QSettings('Understudy','FourthWall')
        self.remove_background.setChecked(self.background_settings.value('remove_background',False,type=bool))
        self.remove_background.setToolTip('Use the existing local U²-Net model. Original framing and depth are preserved.')
        self.remove_background.clicked.connect(lambda checked:self.background_settings.setValue('remove_background',checked))
        form.addRow(self.remove_background)
        self.cut=QSpinBox()
        self.cut.setRange(0,95)
        self.cut.setValue(0)
        self.cut.setSuffix('%')
        form.addRow('Far cutoff',self.cut)
        self.reverse=QCheckBox('Reverse near and far')
        form.addRow(self.reverse)
        self.balance=QCheckBox('Spread original depth layout')
        self.balance.setChecked(True)
        self.learn=QCheckBox('Use local model')
        self.learn.setEnabled(tutor.available())
        form.addRow(self.balance)
        form.addRow(self.learn)
        from .edge_dialog import Controls
        self.cleanup=QCheckBox('Refine edges before separation')
        self.cleanup.setChecked(True)
        form.addRow(self.cleanup)
        self.edges=Controls(form)
        self.cleanup.toggled.connect(self.invalidate)
        for field in self.edges.fields.values():
            field.valueChanged.connect(self.invalidate)
        hint=QLabel('Start at 0% for landscapes. Try 15% to drop a distant wall. FLUX can shift details and needs local ComfyUI.')
        hint.setWordWrap(True)
        form.addRow(hint)
        self.start_button=QPushButton('Separate')
        self.start_button.setObjectName('gold')
        self.start_button.clicked.connect(self.start)
        form.addRow(self.start_button)
        self.progress=QProgressBar()
        self.progress.setValue(0)
        right.addWidget(self.progress)
        self.status=QLabel('One photo becomes a new aligned stack.')
        self.status.setWordWrap(True)
        right.addWidget(self.status)
        self.target=QComboBox()
        self.target.currentIndexChanged.connect(self.review.update_image)
        right.addWidget(QLabel('Move a region to'))
        right.addWidget(self.target)
        self.move=QCheckBox('Click preview to reassign')
        right.addWidget(self.move)
        self.selection=QComboBox()
        self.selection.addItems(['Click region','Box: whole regions','Box: ink inside only','Box: lock ink','Box: unlock ink','Box: set face region'])
        self.selection.currentIndexChanged.connect(lambda i:self.view.setCurrentText('Photo') if i==5 else None)
        right.addWidget(self.selection)
        description=QLabel('Enable reassignment, choose a pane, then click or drag. For face zones select The Artist, switch to Photo and draw a box around the face (not the crown). Locks last until this dialog closes.')
        description.setWordWrap(True)
        right.addWidget(description)
        self.show_locks=QCheckBox('Highlight protected ink')
        self.show_locks.setChecked(True)
        self.show_locks.toggled.connect(self.review.update_image)
        right.addWidget(self.show_locks)
        self.artist_balance=QSpinBox()
        self.artist_balance.setRange(0,100)
        self.artist_balance.setValue(65)
        self.artist_balance.setSuffix('%')
        self.artist_spread=QSpinBox()
        self.artist_spread.setRange(0,200)
        self.artist_spread.setValue(100)
        self.artist_spread.setSuffix('%')
        artist_form=QFormLayout()
        artist_form.addRow('Artist balance',self.artist_balance)
        artist_form.addRow('Depth spread',self.artist_spread)
        right.addLayout(artist_form)
        self.replan_button=QPushButton('Replan Artist (keep locks)')
        self.replan_button.clicked.connect(self.replan_artist)
        right.addWidget(self.replan_button)
        self.preview_button=QPushButton('Inspect parallax…')
        self.preview_button.clicked.connect(lambda:artist.preview(self) if self.result_map is not None else None)
        right.addWidget(self.preview_button)
        self.compact=QCheckBox('Remove empty physical slots on apply')
        right.addWidget(self.compact)
        self.undo=QPushButton('Undo move / lock')
        self.undo.clicked.connect(self.revert)
        right.addWidget(self.undo)
        tools=QHBoxLayout()
        right.addLayout(tools)
        self.teach=QPushButton('Approve && Teach')
        self.teach.setEnabled(False)
        self.teach.clicked.connect(self.approve)
        tools.addWidget(self.teach)
        train=QPushButton('Train & evaluate'.replace('&','&&'))
        train.clicked.connect(self.train_model)
        tools.addWidget(train)
        right.addStretch()
        self.apply=QPushButton('Use these panes')
        self.apply.clicked.connect(self.accept)
        self.apply.setEnabled(False)
        right.addWidget(self.apply)
        self.cancel=QPushButton('Close')
        self.cancel.clicked.connect(self.reject)
        right.addWidget(self.cancel)
        for control in (self.method,self.count,self.style,self.detail,self.cut,self.reverse,self.balance,self.learn,self.remove_background):
            signal=(control.currentIndexChanged if isinstance(control,QComboBox) else
                    control.toggled if isinstance(control,QCheckBox) else control.valueChanged)
            signal.connect(self.invalidate)

    def apply_preset(self,name):
        preset=layouts.PRESETS.get(name)
        if preset is None:
            return
        self.detail.setCurrentIndex([7,13,23].index(preset['detail']))
        self.balance.setChecked(preset['balance'])
        self.remove_background.setChecked(name in ('Portrait','Animals'))
        self.cleanup.setChecked(True)
        for key in ('smoothing','noise','preserve'):
            self.edges.fields[key].setValue(preset[key])
        self.edges.fields['weight'].setValue(0)
        self.invalidate()

    def approve(self):
        if self.job or self.result_map is None:
            return
        if QMessageBox.question(self,'Save local lesson','Save the processed photo, predictions and corrections in '+str(tutor.ROOT)+'?')!=QMessageBox.StandardButton.Yes:
            return
        try:
            path=tutor.approve(self.result_map)
            self.status.setText('Saved lesson '+path.name)
            self.teach.setEnabled(False)
        except Exception as exc:
            QMessageBox.warning(self,'Lesson failed',str(exc))

    def train_model(self):
        if self.job:
            return
        try:
            message=tutor.train(getattr(self.result_map,"kind","legacy"))
            self.learn.setEnabled(tutor.available())
            QMessageBox.information(self,'Local evaluation',message)
        except Exception as exc:
            QMessageBox.warning(self,'Training failed',str(exc))

    def invalidate(self,*args):
        self.teach.setEnabled(False)
        self.apply.setEnabled(False)
        self.history.clear()
        self.result_map=None
        self.candidates=[]
        self.histories=[]
        self.arrangement.setEnabled(False)
        self.compare.setEnabled(False)
        self.quality.setText('Generate a photo to compare layouts.')
        self.review.image=None
        self.review.update()
        self.target.clear()
        self.progress.setValue(0)
        self.status.setText('Click Separate to generate a new preview.')

    def choose(self):
        path,_=QFileDialog.getOpenFileName(self,'Choose photograph','','Photos (*.png *.webp *.jpg *.jpeg *.tiff *.tif *.bmp)')
        if path:
            self.path=Path(path)
            self.file.setText(self.path.name)
            self.invalidate()

    def start(self):
        if not self.path:
            self.choose()
            if not self.path:
                return
        renderer=render if self.style.currentIndex()==1 else None
        if self.style.currentIndex()==2:
            path,_=QFileDialog.getOpenFileName(self,'Aligned stencil • black on white or transparent','','Artwork (*.jpg *.jpeg *.webp *.png)')
            if not path:
                return
            renderer=lambda source,report:matched_stencil(path,source)
        self.invalidate()
        self.settings.setEnabled(False)
        self.cancel.setText('Cancel processing')
        opts=dict(balance=self.balance.isChecked(),learn=self.learn.isChecked(),path=self.path,count=self.count.value(),mode=self.method.currentText(),
                  detail=[7,13,23][self.detail.currentIndex()],cut=self.cut.value(),
                  reverse=self.reverse.isChecked(),remove_background=self.remove_background.isChecked(),flux=renderer,refinement=self.edges.values() if self.cleanup.isChecked() else None)
        self.job=Job(opts,self)
        self.job.progress.connect(self.update_status)
        self.job.failed.connect(self.failed)
        self.job.ready.connect(self.ready)
        self.job.finished.connect(self.job_done)
        self.job.start()

    def failed(self,text):
        self.status.setText(text[:260])
        self.progress.setValue(0)

    def update_status(self,n,text):
        self.progress.setValue(n)
        self.status.setText(text)

    def job_done(self):
        self.settings.setEnabled(True)
        self.cancel.setText('Close')
        self.job.deleteLater()
        self.job=None
        self.apply.setEnabled(self.result_map is not None)

    def ready(self,result):
        self.candidates=result if isinstance(result,list) else [result]
        self.histories=[[] for _ in self.candidates]
        for r in self.candidates:
            if not hasattr(r,"locked"):
                r.locked=np.zeros_like(r.ink)
        self.arrangement.blockSignals(True)
        self.arrangement.setCurrentIndex(0)
        self.arrangement.blockSignals(False)
        self.arrangement.setEnabled(len(self.candidates)>1)
        self.compare.setEnabled(len(self.candidates)>1)
        self.result_map=self.candidates[0]
        self.history=self.histories[0]
        self.target.clear()
        result=self.result_map
        for i in range(result.count):
            self.target.addItem(f'Pane {i+1:02}')
        self.view.setCurrentIndex(0)
        self.apply.setEnabled(self.job is None)
        self.update_counts()

    def switch_layout(self,index):
        if not 0<=index<len(self.candidates):
            return
        self.result_map=self.candidates[index]
        self.history=self.histories[index]
        self.update_counts()

    def update_counts(self):
        r=self.result_map
        self.teach.setEnabled(True)
        amounts=np.bincount(r.owners[r.ink],minlength=r.count)
        for i,n in enumerate(amounts):
            self.target.setItemText(i,f'{i+1:02}   /   {n:,} ink pixels')
        self.status.setText(f'{r.objects} SAM masks · {np.count_nonzero(amounts)} of {r.count} panes with ink. Empty panes keep their slots.')
        self.quality.setText(layouts.report(r)+f"\nModel: {getattr(r,'version','baseline')} · {r.locked.sum():,} protected ink pixels. {artist.suggest(r)} occupied slots.")
        if getattr(r,"kind","")=="artist":
            self.quality.setText(self.quality.text()+("\nFace zones active (approximate)." if r.face_box else "\nNo face detected. Object/depth groups; draw face box if needed."))
        self.review.update_image()

    def apply_selection(self,selected):
        r=self.result_map
        if r is None or not np.any(selected & r.ink):
            self.status.setText('No ink selected. Try a nearby feature.')
            return
        selected=selected & ~r.locked
        if not (selected & r.ink).any():
            self.status.setText("Selected ink is protected.")
            return
        self.remember_edit()
        r.owners[selected]=self.target.currentIndex()
        self.update_counts()

    def assign(self,y,x):
        r=self.result_map
        if r is None:
            return
        if not self.move.isChecked():
            self.target.setCurrentIndex(int(r.owners[y,x]))
            return
        selected=(r.regions==r.regions[y,x])
        self.apply_selection(selected)

    def assign_box(self,start,end):
        r=self.result_map
        if r is None:
            return
        y0,y1=sorted((start[0],end[0]))
        x0,x1=sorted((start[1],end[1]))
        mask=np.zeros_like(r.ink)
        mask[y0:y1+1,x0:x1+1]=True
        mode=self.selection.currentIndex()
        if mode==5:
            if getattr(r,'kind','')!='artist':
                self.status.setText('Select The Artist first.')
                return
            if min(x1-x0,y1-y0)<8:
                self.status.setText('Draw a larger face rectangle.')
                return
            if self.history and QMessageBox.question(self,'Replan face zones','Replace unlocked region edits and reset undo history? Protected ink stays on its pane.')!=QMessageBox.StandardButton.Yes:
                return
            fresh=artist.build(r.artist_source,(x0,y0,x1-x0+1,y1-y0+1),learn=self.learn.isChecked(),
                               balance=self.artist_balance.value(),spread=self.artist_spread.value())
            fresh.locked=r.locked.copy()
            fresh.owners[fresh.locked]=r.owners[fresh.locked]
            self.history.clear()
            self.candidates[self.arrangement.currentIndex()]=self.result_map=fresh
            self.update_counts()
            self.status.setText('Face zones replanned; unlocked edits and previous undo history cleared.')
            return
        if mode in (3,4):
            self.remember_edit()
            r.locked[mask & r.ink]=(mode==3)
            self.update_counts()
            return
        if mode==1:
            ids=np.unique(r.regions[mask&r.ink])
            mask=np.isin(r.regions,ids)
        else:
            mask &= r.ink
        self.apply_selection(mask)

    def remember_edit(self):
        r=self.result_map
        self.history.append((r.owners.copy(),r.locked.copy(),getattr(r,'initial',None),getattr(r,'predicted',None),getattr(r,'version','baseline')))
        del self.history[:-12]

    def replan_artist(self):
        r=self.result_map
        if r is None or getattr(r,'kind','')!='artist':
            self.status.setText('Select The Artist first.')
            return
        self.remember_edit()
        artist.replan(r,self.artist_balance.value(),self.artist_spread.value(),self.learn.isChecked())
        self.update_counts()

    def revert(self):
        if self.history:
            r=self.result_map
            r.owners,r.locked,initial,predicted,r.version=self.history.pop()
            if initial is not None:
                r.initial=initial
            if predicted is not None:
                r.predicted=predicted
            self.update_counts()

    def reject(self):
        if self.job is not None:
            self.job.requestInterruption()
            self.status.setText('Stopping after this inference step…')
            return
        super().reject()

    def closeEvent(self,event):
        if self.job is not None:
            self.reject()
            event.ignore()
        else:
            super().closeEvent(event)
