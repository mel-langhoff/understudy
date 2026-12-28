"""The Fourth Wall desktop workspace."""
from copy import copy
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QUrl
from PySide6.QtGui import (QDesktopServices, QIcon, QPixmap, QShortcut, QKeySequence,
                            QColor)
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QPushButton, QLabel,
    QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox, QDoubleSpinBox, QListWidget,
    QListWidgetItem, QFileDialog, QMessageBox, QScrollArea, QColorDialog, QSlider, QInputDialog, QDialog)
from .model import Scene, Pane, artwork, WOOD, BACK, MATERIAL
from .viewport import View, bitmap
from .demo import demo
from .export import export
from .editor import Editor
from .base_plan import BaseDialog


STYLE = """
QWidget {background:#101821;color:#e3e9ee;font:13px "Segoe UI";}
QLabel#title {color:#f5d596;font:bold 22px Georgia;letter-spacing:2px;}
QLabel#section {color:#efc680;font:bold 11px "Segoe UI";letter-spacing:1.6px;}
QLabel#small {color:#9bb1c0;font-size:11px;}
QPushButton,QComboBox,QDoubleSpinBox {background:#1b2937;border:1px solid #344757;padding:6px;border-radius:5px;}
QPushButton {font-weight:600;padding:7px 9px;}
QPushButton:hover,QComboBox:hover,QDoubleSpinBox:hover {border-color:#e6be7c;background:#263849;}
QPushButton:checked {background:#11444c;color:#aef9ee;border-color:#5ab4ad;}
QPushButton#gold {background:#efcb8a;color:#19202a;border-color:#ffe1ae;}
QPushButton#gold:hover {background:#ffe0ac;}
QPushButton:disabled {color:#688092;}
QListWidget,QScrollArea {border:0;}
QListWidget::item {margin:2px 0;padding:4px;border:1px solid #203041;background:#15212d;border-radius:5px;}
QListWidget::item:selected {background:#15404a;border-color:#67d6ce;color:#fff;}
QListWidget::indicator {width:13px;height:13px;border:1px solid #788596;border-radius:7px;}
QListWidget::indicator:checked {background:#7ce6d6;border-color:#b4f9ea;}
QSlider::groove:horizontal {height:4px;background:#334552;border-radius:2px;}
QSlider::sub-page:horizontal {background:#5bcaba;}
QSlider::handle:horizontal {background:#f6d49c;width:13px;margin:-5px 0;border-radius:6px;}
QScrollBar:vertical {width:8px;background:#111922;}
QScrollBar::handle:vertical {background:#41586a;min-height:28px;}
QToolTip {background:#203242;color:white;}
"""


def label(text,style='small'):
    w=QLabel(text)
    w.setObjectName(style)
    return w


def row(layout):
    r=QHBoxLayout()
    r.setSpacing(6)
    layout.addLayout(r)
    return r


def button(layout,name,fn,*,toggle=False,gold=False,tip=''):
    b=QPushButton(name)
    b.setCheckable(toggle)
    if gold:
        b.setObjectName('gold')
    if tip:
        b.setToolTip(tip)
    b.clicked.connect(lambda checked: fn(checked) if toggle else fn())
    layout.addWidget(b)
    return b


def snapshot(scene):
    # Pixel sources are immutable and shared across undo steps.
    state=copy(scene)
    state.panes=[copy(p) for p in scene.panes]
    return state


class Studio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1340,850)
        self.setMinimumSize(0,0)
        self.locked=True
        self.bindings=[]
        self.view=View()
        self.view.camera.connect(self.camera)
        self.view.begin.connect(self.remember)
        self.view.moved.connect(self.move_art)
        self.view.imported.connect(self.drop_stencils)
        root=QWidget()
        self.setCentralWidget(root)
        outer=QVBoxLayout(root)
        outer.setContentsMargins(18,12,18,10)
        outer.setSpacing(12)
        top=row(outer)
        top.addWidget(label('THE FOURTH WALL','title'))
        top.addStretch()
        button(top,'New',self.new_template)
        button(top,'Demo',lambda:self.replace(demo()))
        button(top,'Open',self.open_file)
        button(top,'Save',self.save)
        button(top,'Save as',lambda:self.save(True))
        button(top,'Snapshot',self.shot)
        button(top,'Export templates',self.output,gold=True)
        button(top,'Workbench…',self.workbench)
        body=row(outer)
        body.setSpacing(15)
        left=QWidget()
        left.setFixedWidth(230)
        body.addWidget(left)
        panes=QVBoxLayout(left)
        panes.setContentsMargins(0,0,0,0)
        panes.setSpacing(7)
        self.count=label('','section')
        panes.addWidget(self.count)
        panes.addWidget(label('Front to back   /   Dot toggles visibility'))
        self.list=QListWidget()
        self.list.setIconSize(QSize(30,36))
        self.list.currentRowChanged.connect(self.select)
        self.list.itemChanged.connect(self.visibility)
        self.list.itemDoubleClicked.connect(lambda _:self.pick())
        button(panes,'Separate into layers',self.separate_stencil,gold=True).setObjectName('primary')
        panes.addWidget(self.list,1)
        r=row(panes)
        button(r,'+ Pane',self.add)
        button(r,'Remove',self.remove)
        r=row(panes)
        button(r,'Duplicate',self.duplicate)
        button(r,'Rename',self.rename)
        r=row(panes)
        button(r,'↑  Forward',lambda:self.shift(-1))
        button(r,'↓  Back',lambda:self.shift(1))
        from .tutor import gallery
        button(panes,'Local lessons…',lambda:gallery(self))
        button(panes,'Photo to panes…',self.photo_to_panes)
        button(panes,'Import artwork…',self.pick,gold=False,tip='Replace selected artwork. Multiple files fill consecutive panes.')
        mid=QVBoxLayout()
        body.addLayout(mid,1)
        r=row(mid)
        button(r,'Front',self.front)
        button(r,'Reset view',self.view.home)
        button(r,'Crisp preview',lambda v:self.mode('crisp',v),toggle=True,tip='Suppress artwork glow and show full-resolution hard edges. Preview only.')
        self.explode=button(r,'Explode',lambda v:self.mode('spread',v),toggle=True)
        self.solo=button(r,'Solo',lambda v:self.mode('solo',v),toggle=True)
        self.edit=button(r,'Move art',lambda v:self.mode('edit',v),toggle=True)
        mid.addWidget(self.view,1)
        r=row(mid)
        button(r,'Engrave pane…',self.engrave,gold=True)
        button(r,'Base planner…',self.base_plan)
        from . import proof
        button(r,'Proof',lambda:proof.show(self))
        button(r,'Refine edges…',self.refine_edges)
        button(r,'Repair layers…',self.repair_layers)
        from PySide6.QtCore import QTimer
        self.orbit=QTimer(self)
        self.orbit.setInterval(40)
        self.direction=1
        self.orbit.timeout.connect(self.sweep)
        button(r,'Parallax',lambda on:self.orbit.start() if on else self.orbit.stop(),toggle=True)
        r=row(mid)
        self.undo_btn=button(r,'Undo',lambda:self.history(self.past,self.future))
        self.redo_btn=button(r,'Redo',lambda:self.history(self.future,self.past))
        r.addStretch()
        self.size_info=label('')
        r.addWidget(self.size_info)
        scroll=QScrollArea()
        scroll.setFixedWidth(261)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.addWidget(scroll)
        controls=QWidget()
        scroll.setWidget(controls)
        right=QVBoxLayout(controls)
        right.setContentsMargins(0,0,11,0)
        right.setSpacing(8)
        self.active=label('ARTWORK','section')
        right.addWidget(self.active)
        self.make_form(right)
        self.slider('Scale','scale',5,400,True,100)
        self.slider('Rotation','angle',-180,180,True)
        self.slider('Threshold','threshold',1,255,True)
        self.spin('X offset','x',-32,32,.05,True)
        self.spin('Y offset','y',-32,32,.05,True)
        r=row(right)
        self.flip=button(r,'Mirror',lambda v:self.change(True,'mirror',v),toggle=True)
        self.inv=button(r,'Invert',lambda v:self.change(True,'invert',v),toggle=True)
        button(r,'Reset',self.reset_art)
        button(right,'Clear artwork',self.clear_art)
        right.addSpacing(6)
        right.addWidget(label('PANE GEOMETRY    /    IN','section'))
        self.make_form(right)
        for title,key,lo,hi,step in [('Width','width',1,16,.25),('Height','height',1,16,.25),
                ('Thickness','thickness',.01,.5,.025),('Air gap','gap',0,2,.025)]:
            self.spin(title,key,lo,hi,step)
        right.addSpacing(6)
        right.addWidget(label('LIGHT & MATERIALS','section'))
        colors=row(right)
        for col in ['#ffe2a0','#ffffff','#72ebff','#8dffbc','#bc92ff','#ff519e']:
            b=button(colors,'',lambda c=col:self.change(False,'led',c))
            b.setFixedSize(26,24)
            b.setStyleSheet(f'background:{col};border:1px solid white;border-radius:6px')
            b.setAccessibleName('Light '+col)
        button(colors,'…',self.color)
        self.make_form(right)
        self.slider('LED','brightness',0,100)
        for title,key,items in [('Pane','material',MATERIAL),('Base','wood',WOOD),('Stage','backdrop',BACK)]:
            widget=QComboBox()
            widget.addItems(list(items))
            widget.currentTextChanged.connect(lambda val,k=key:self.change(False,k,val))
            self.form.addRow(title,widget)
            self.bindings.append((False,key,widget.setCurrentText))
        right.addStretch()
        self.footer=label('Drop artwork on the stage   •   Ctrl+S saves a portable project   •   Export includes visible panes only')
        outer.addWidget(self.footer)
        for key,fn in [('Ctrl+Z',self.undo_btn.click),('Ctrl+Y',self.redo_btn.click),('Ctrl+I',self.pick)]:
            shortcut=QShortcut(QKeySequence(key),self);shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut);shortcut.activated.connect(fn)
        self.dirty=False
        self.replace(Scene(material='Glass',panes=[Pane('Empty pane')]))
        self.footer.setText('Select Separate into layers to import a finished stencil, or use Open for an existing .wall project.')

    def separate_stencil(self, image=None, name=None, photo=None):
        from .stencil_workspace import Workspace
        dialog=Workspace(self)
        if image is not None:
            dialog.set_source(image.copy(),name or 'Studio stencil')
            if photo is not None:dialog.photo=photo.copy()
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0,dialog.separate)
        else:
            dialog.open_stencil()
            if dialog.image is None:dialog.deleteLater();return
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0,dialog.separate)
        dialog.exec();dialog.deleteLater()

    def drop_stencils(self, paths):
        if len(paths)==1:
            try:
                from .stencil_workspace import read
                self.separate_stencil(read(paths[0]),Path(paths[0]).name)
            except Exception as exc:self.error(exc)
        else:self.import_files(paths)

    def repair_layers(self):
        try:
            from .repair import show
            result=show(self)
            if result is not None:
                self.remember()
                self.scene=result
                self.sync(True)
                self.footer.setText('Connected contours reassigned. Undo restores original panes.')
        except Exception as exc:
            self.error(exc)

    def refine_edges(self):
        try:
            from .edge_dialog import EdgeDialog
            dialog=EdgeDialog(self.scene,self)
            if dialog.exec()==QDialog.DialogCode.Accepted:
                self.remember()
                self.scene=dialog.refined_scene
                self.sync(True)
                self.footer.setText('Edges refined across visible panes. Undo restores original artwork.')
            dialog.deleteLater()
        except Exception as exc:
            self.error(exc)

    def sweep(self):
        if abs(self.view.yaw)>=32:
            self.direction=-1 if self.view.yaw>0 else 1
        self.view.yaw+=self.direction*.45
        self.view.update()

    def photo_to_panes(self,checked=False,path=None):
        try:
            from .magician import Magician
        except ImportError as exc:return self.error('Photo depth requires existing OpenCV/ONNX dependencies: '+str(exc))
        dialog=Magician(self.scene,self)
        if path:
            dialog.path=Path(path)
            dialog.file.setText(dialog.path.name)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            if self.confirm():
                fresh=copy(self.scene)
                fresh.panes=dialog.result_map.panes(compact=dialog.compact.isChecked())
                self.dirty=False
                self.replace(fresh)
                self.dirty=True
                self.refresh()
                self.front()
                self.footer.setText('New composition · Front is aligned. Try Explode or Solo, then save as a .wall project.')
        dialog.deleteLater()

    def new_template(self):
        templates={'Ten panes · 4 × 6':(10,4,6),'Ten panes · 6 × 4':(10,6,4),
                   'Five panes · 8 × 10':(5,8,10),'Three panes · 4 × 4':(3,4,4),
                   'One pane · 4 × 6':(1,4,6)}
        name,ok=QInputDialog.getItem(self,'New composition','Template',list(templates),0,False)
        if ok:
            n,w,h=templates[name]
            self.replace(Scene(width=w,height=h,panes=[Pane(f'Pane {i+1:02}') for i in range(n)]))

    def engrave(self):
        dialog=Editor(self.scene,self.view.selected,self)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.remember()
            self.scene.panes[self.view.selected]=dialog.draft.result(self.pane)
            self.sync(True)

    def base_plan(self):
        BaseDialog(self.scene,self).exec()

    def duplicate(self):
        if len(self.scene.panes)>=24:
            return self.error('Maximum 24 panes.')
        self.remember()
        p=copy(self.pane)
        p.name=(p.name+' copy')[:512]
        self.view.selected+=1
        self.scene.panes.insert(self.view.selected,p)
        self.sync(True)

    def rename(self):
        name,ok=QInputDialog.getText(self,'Rename pane','Name',text=self.pane.name)
        if ok and name.strip():
            self.remember()
            self.pane.name=name.strip()[:512]
            self.sync(True)

    def make_form(self,layout):
        self.form=QFormLayout()
        self.form.setVerticalSpacing(7)
        self.form.setHorizontalSpacing(9)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.addLayout(self.form)

    def spin(self,title,key,lo,hi,step,local=False):
        widget=QDoubleSpinBox()
        widget.setDecimals(3)
        widget.setRange(lo,hi)
        widget.setSingleStep(step)
        widget.setKeyboardTracking(False)
        widget.valueChanged.connect(lambda value:self.change(local,key,value))
        self.form.addRow(title,widget)
        self.bindings.append((local,key,widget.setValue))

    def slider(self,title,key,lo,hi,local=False,factor=1):
        r=QHBoxLayout()
        bar=QSlider(Qt.Orientation.Horizontal)
        bar.setRange(lo,hi)
        value=label('')
        value.setFixedWidth(36)
        def update(v):
            value.setText(str(v)+('%' if key in ('scale','brightness') else ''))
            self.change(local,key,v/factor if factor!=1 else v)
        bar.valueChanged.connect(update)
        bar.sliderPressed.connect(self.remember)
        bar.setProperty('field',key)
        r.addWidget(bar)
        r.addSpacing(4)
        r.addWidget(value)
        self.form.addRow(title,r)
        def setter(v):
            bar.setValue(round(v*factor))
            value.setText(str(bar.value())+('%' if key in ('scale','brightness') else ''))
        self.bindings.append((local,key,setter))

    @property
    def pane(self):
        return self.scene.panes[self.view.selected]

    def sync(self, rebuild=False):
        self.locked=True
        self.view.scene=self.scene
        if rebuild:
            self.view.cache.clear()
            self.list.clear()
            for i,p in enumerate(self.scene.panes):
                it=QListWidgetItem(f'{i+1:02}   {p.name[:20]}')
                it.setToolTip(p.name)
                if p.source is not None:
                    small=p.source.copy()
                    small.thumbnail((30,36))
                    it.setIcon(QIcon(QPixmap.fromImage(bitmap(pane_icon(small),'#c0edf0'))))
                it.setCheckState(Qt.CheckState.Checked if p.visible else Qt.CheckState.Unchecked)
                self.list.addItem(it)
            self.list.setCurrentRow(self.view.selected)
        self.active.setText(f'ARTWORK    /    {self.view.selected+1:02}')
        self.count.setText(f'PANES    /    {len(self.scene.panes):02}')
        self.flip.setChecked(self.pane.mirror)
        self.inv.setChecked(self.pane.invert)
        for local,key,setter in self.bindings:
            setter(getattr(self.pane if local else self.scene,key))
        self.locked=False
        self.refresh()

    def refresh(self):
        d=self.scene
        self.size_info.setText(f'{d.width:g} × {d.height:g} in    /    Stack {d.depth:.3f} in')
        self.undo_btn.setEnabled(bool(self.past))
        self.redo_btn.setEnabled(bool(self.future))
        self.setWindowTitle(('• ' if self.dirty else '')+(self.path.name if self.path else 'Untitled')+'  —  The Fourth Wall')
        self.view.update()

    def remember(self):
        if self.locked:
            return
        self.past.append((snapshot(self.scene),self.view.selected))
        self.past=self.past[-30:]
        self.future.clear()
        self.dirty=True
        self.refresh()

    def history(self,source,dest):
        if source:
            dest.append((snapshot(self.scene),self.view.selected))
            self.scene,self.view.selected=source.pop()
            self.dirty=True
            self.sync(True)

    def change(self,local,key,value):
        if self.locked:
            return
        obj=self.pane if local else self.scene
        if getattr(obj,key)==value:
            return
        if not any(s.isSliderDown() for s in self.findChildren(QSlider)):
            self.remember()
        setattr(obj,key,value)
        self.refresh()

    def camera(self):
        if hasattr(self,'footer'):
            self.footer.setText('Camera only   •   Orbit and exploded spacing do not affect template dimensions.')

    def front(self):
        self.view.yaw=self.view.pitch=0
        self.view.zoom=1
        self.view.update()

    def mode(self,attr,val):
        setattr(self.view,attr,val)
        if attr=='spread' and val and abs(self.view.yaw)<12:
            self.view.yaw=28
        self.view.update()

    def select(self,i):
        if not self.locked and i>=0:
            self.view.selected=i
            self.sync()

    def visibility(self,it):
        if not self.locked:
            self.remember()
            self.scene.panes[self.list.row(it)].visible=it.checkState()==Qt.CheckState.Checked
            self.refresh()

    def move_art(self,dx,dy):
        p=self.pane
        p.x=max(-32,min(32,p.x+dx))
        p.y=max(-32,min(32,p.y+dy))
        self.sync()

    def reset_art(self):
        self.remember()
        p=self.pane
        p.x=p.y=p.angle=0
        p.threshold=160
        p.scale=1
        p.invert=p.mirror=False
        self.sync()

    def clear_art(self):
        self.remember()
        self.scene.panes[self.view.selected]=Pane('Empty')
        self.sync(True)

    def add(self):
        if len(self.scene.panes)>=24:
            return self.error('This prototype supports up to 24 panes.')
        self.remember()
        self.view.selected+=1
        self.scene.panes.insert(self.view.selected,Pane('Empty'))
        self.sync(True)

    def remove(self):
        if len(self.scene.panes)==1:
            return self.error('Keep one pane. Use Clear artwork to empty it.')
        self.remember()
        self.scene.panes.pop(self.view.selected)
        self.view.selected=min(self.view.selected,len(self.scene.panes)-1)
        self.sync(True)

    def shift(self,step):
        i=self.view.selected
        panes=self.scene.panes
        if 0<=i+step<len(panes):
            self.remember()
            panes.insert(i+step,panes.pop(i))
            self.view.selected+=step
            self.sync(True)

    def color(self):
        c=QColorDialog.getColor(QColor(self.scene.led),self)
        if c.isValid():
            self.change(False,'led',c.name())

    def pick(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Select artwork','','Artwork (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)')
        self.import_files(paths)

    def import_files(self,paths):
        if not paths:
            return
        start=self.view.selected
        if start+len(paths)>24:
            return self.error('Choose fewer images or select an earlier pane. Maximum 24 panes.')
        if len(paths)>1 and QMessageBox.question(self,'Import',f'Replace artwork starting at pane {start+1} with {len(paths)} images?')!=QMessageBox.StandardButton.Yes:
            return
        try:
            images=[artwork(f) for f in paths]
        except Exception as exc:
            return self.error(exc)
        self.remember()
        for j,img in enumerate(images):
            p=Pane(Path(paths[j]).stem)
            p.source=img
            self.scene.panes[start+j:start+j+1]=[p]
        self.sync(True)
        self.footer.setText('Dark pixels engrave. Adjust Threshold or Invert for white artwork. Transparent pixels stay clear.')

    def error(self,exc):
        QMessageBox.warning(self,'Fourth Wall',str(exc))

    def confirm(self):
        if not self.dirty:
            return True
        opt=QMessageBox.StandardButton
        choice=QMessageBox.question(self,'Unsaved composition','Save your changes?',opt.Save|opt.Discard|opt.Cancel,opt.Save)
        return choice==opt.Discard or (choice==opt.Save and self.save())

    def closeEvent(self,event):
        if not self.confirm():
            event.ignore()

    def replace(self,scene,path=None):
        if not self.confirm():
            return
        self.scene,self.path,self.dirty=scene,path,False
        self.past,self.future=[],[]
        self.view.selected=0
        for btn in (self.explode,self.solo,self.edit):
            if btn.isChecked():
                btn.click()
        self.view.home()
        self.sync(True)
        self.footer.setText('Drop artwork on the stage   •   Ctrl+S saves a portable project   •   Export includes visible panes only')

    def save(self,ask=False):
        path=self.path
        if ask or path is None:
            fn,_=QFileDialog.getSaveFileName(self,'Save project','Composition.wall','Fourth Wall (*.wall)')
            if not fn:
                return False
            path=Path(fn if fn.lower().endswith('.wall') else fn+'.wall')
        try:
            self.scene.save(path)
        except Exception as exc:
            self.error(exc)
            return False
        self.path,self.dirty=path,False
        self.refresh()
        self.footer.setText(f'Saved  ·  {path}')
        return True

    def open_file(self):
        fn,_=QFileDialog.getOpenFileName(self,'Open project','','Fourth Wall (*.wall)')
        if fn:
            try:
                self.replace(Scene.load(fn),Path(fn))
            except Exception as exc:
                self.error(exc)

    def shot(self):
        fn,_=QFileDialog.getSaveFileName(self,'Save preview','Fourth Wall.png','PNG (*.png)')
        if fn and not self.view.grab().save(fn,'PNG'):
            self.error('Unable to save preview')

    def workbench(self):
        try:
            from .workbench import show
            show(self.scene,self)
        except Exception as exc:self.error(exc)

    def output(self):
        base=QFileDialog.getExistingDirectory(self,'Choose a parent folder for your templates')
        if base:
            try:
                folder=Path(base)/datetime.now().strftime('Fourth-Wall-%Y%m%d-%H%M%S-%f')
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                try:
                    export(self.scene,folder)
                finally:
                    QApplication.restoreOverrideCursor()
                self.footer.setText(f'Exported to {folder}   •   Print at 100%')
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
            except Exception as exc:
                self.error(exc)


def pane_icon(img):
    from PIL import ImageOps
    return ImageOps.invert(img.convert('L')) if img.getchannel('A').getextrema()==(255,255) else img.getchannel('A')


def main():
    app=QApplication([])
    app.setStyle('Fusion')
    palette=app.palette()
    palette.setColor(palette.ColorRole.ButtonText,QColor("#f1ce8a"))
    palette.setColor(palette.ColorRole.Text,QColor("#e4e9ec"))
    palette.setColor(palette.ColorRole.Base,QColor("#172631"))
    palette.setColor(palette.ColorRole.Button,QColor("#223646"))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    window=Studio()
    import sys
    if len(sys.argv)>1 and sys.argv[1].lower().endswith('.wall'):
        window.replace(Scene.load(Path(sys.argv[1])))
        window.front()
    window.showMaximized()
    if len(sys.argv)>2 and sys.argv[1]=='--photo':
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0,lambda:window.photo_to_panes(path=sys.argv[2]))
    return app.exec()
