import queue
import threading
from pathlib import Path
from PySide6.QtCore import Qt,QRect,QSettings,QThread,Signal,QTimer,QStandardPaths
from PySide6.QtGui import QColor,QImage,QPainter,QFont,QPixmap,QPen,QShortcut,QKeySequence
from PySide6.QtWidgets import (QDialog,QLabel,QVBoxLayout,QHBoxLayout,QPushButton,QScrollArea,
    QFileDialog,QComboBox,QMessageBox,QApplication,QLineEdit,QToolTip,QWidget,QSplitter,QSizePolicy)
from .render import Engine, label, pack, MONO

def tile(i):
    if i==1:return QRect(54,248,484,552)
    if i<10:r,c=divmod(i-2,4);c+=2
    else:r,c=divmod(i-10,6);r+=2
    return QRect(54+c*250,248+r*285,234,267)

def qt(im):
    return QImage(im.tobytes(),im.width,im.height,im.width*3,QImage.Format.Format_RGB888).copy()

def poster(images,title,mono):
    sheet=QImage(1600,3200,QImage.Format.Format_RGB32)
    dark='#123636';cream='#fff5dc';rust='#9e401d';gold='#f3c267'
    sheet.fill(QColor(dark))
    p=QPainter(sheet)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    def box(x,y,w,h,c):p.fillRect(x,y,w,h,QColor(c))
    def text(x,y,w,h,t,size,col,serif=False,right=False):
        f=QFont('Georgia' if serif else 'Arial')
        f.setPixelSize(size);f.setBold(True)
        p.setFont(f);p.setPen(QColor(col))
        p.drawText(QRect(x,y,w,h),Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft),t)
    box(14,14,1572,3172,cream);box(36,36,1528,188,dark)
    text(66,49,1090,46,'U N D E R S T U D Y    /    A R T   &   S T E N C I L   S T U D I E S',20,gold)
    name=' '.join(title.split()) or 'Portrait'
    if len(name)>14:name=name[:13]+'…'
    text(62,86,1160,123,name+', 57 Ways',min(100,1750//(len(name)+9)),cream,True)
    text(1170,70,352,50,'STENCIL STUDIES' if mono else 'PORTRAIT STUDIES',28,cream,right=True)
    text(1170,116,352,68,'VOL. 02' if mono else 'VOL. 01',46,gold,True,True)
    for i in range(1,58):
        rect=tile(i);x,y,w,h=rect.getRect()
        tag=61 if i==1 else 37
        box(x-2,y-2,w+4,h+4,'#decda9')
        box(x,y,w,h,'#fffefa')
        img=images.get(-i if mono else i)
        if img is not None:
            dest=QRect(x,y,w,h-tag)
            p.save();p.setClipRect(dest)
            size=img.size().scaled(dest.size(),Qt.AspectRatioMode.KeepAspectRatioByExpanding)
            r=QRect(0,0,size.width(),size.height());r.moveCenter(dest.center())
            p.drawImage(r,img);p.restore()
        else:text(x+w//2-30,y+(h-tag)//2-25,60,50,f'{i:02}',34,'#cfbea1')
        y+=h-tag
        code,name=label(-i if mono else i).split('  ',1)
        box(x,y,w,tag,dark if i==1 else cream)
        cw=(72 if mono else 56) if i==1 else (49 if mono else 37)
        text(x+5,y,cw,tag,code,29 if i==1 else 20,gold if i==1 else rust)
        text(x+cw,y,w-cw,tag,name,min(38 if i==1 else 23,int((w-cw-4)*1.65/len(name))),cream if i==1 else dark,i==1)
        if i==1:text(x+360,y,110,tag,'FEATURE',20,gold,right=True)
    text(58,3119,620,48,'UNDERSTUDY   /   57 BABIES',25,dark)
    text(780,3119,757,48,'ONE PORTRAIT  •  57 INTERPRETATIONS',24,rust,right=True)
    p.end()
    return sheet

class Board(QLabel):
    picked=Signal(int)
    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.selected=1
        self.mono=False
    def locate(self,event):
        pos=event.position()* (1600/self.width())
        return next((i for i in range(1,58) if tile(i).contains(pos.toPoint())),0)
    def mousePressEvent(self,event):
        i=self.locate(event)
        if i:self.picked.emit(i)
    def mouseMoveEvent(self,event):
        i=self.locate(event)
        if i:QToolTip.showText(event.globalPosition().toPoint(),label(-i if self.mono else i),self)
    def paintEvent(self,e):
        super().paintEvent(e)
        p=QPainter(self);p.scale(self.width()/1600,self.width()/1600)
        p.setPen(QPen(QColor('#ff226f' if self.iced else '#018879'),7))
        p.drawRect(tile(self.selected));p.end()

class Worker(QThread):
    event=Signal(str,object)
    def __init__(self,source):
        super().__init__()
        self.source=source
        self.jobs=queue.PriorityQueue()
        self.stop=threading.Event()
        self.cancel=threading.Event()
        self.serial=0
    def send(self,kind,data=None):
        self.serial+=1
        self.jobs.put((1 if kind=='thumb' else 0,self.serial,kind,data))
    def run(self):
        engine=None
        try:
            engine=Engine(self.source)
            while not self.stop.is_set():
                _,_,kind,data=self.jobs.get()
                if kind=='stop':break
                if kind=='pack':
                    ids,path=data
                    try:
                        ok=pack(engine,ids,path,lambda j:self.event.emit('progress',(j,len(ids))),self.cancel)
                        self.event.emit('done','Saved '+str(path) if ok else 'Export canceled')
                    except Exception as exc:self.event.emit('done',str(exc))
                elif kind=='thumb':
                    if data in self.wanted:
                        self.event.emit(kind,(data,engine.draw(data,320)))
                elif data==self.current:
                    self.event.emit(kind,(data,engine.draw(data)))
        except Exception as exc:self.event.emit('error',str(exc))
        finally:
            if engine:engine.close()

class Gallery(QDialog):
    def __init__(self,studio,source,iced):
        super().__init__(studio)
        self.studio=studio
        self.source=source
        self.setWindowTitle('Understudy   /   57 Babies')
        screen=studio.screen().availableGeometry()
        self.resize(min(1190,screen.width()-40),min(875,screen.height()-75))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.cache={};self.full=None;self.busy=False;self.failed=False
        self.store=QSettings('Understudy','Desktop')
        self.stars=set(self.store.value('atlas57/stars','').split(','))-{''}
        bg,trim,accent=('#1b081b','#ff49b4','#ffe6ac') if iced else ('#071d23','#54dbc9','#ffe1a0')
        self.setStyleSheet(f"""
        QWidget {{background:{bg};color:#fff5e5;font-size:14px;}}
        QLabel#mast {{font: bold 28px Georgia;color:{accent};}}
        QLabel#style {{font: bold 21px Georgia;color:{accent};}}
        QPushButton,QLineEdit,QComboBox {{background:#ffffff0a;border:1px solid {trim};border-radius:6px;padding:7px;font-weight:bold;}}
        QPushButton:hover,QPushButton:checked {{background:{trim};color:#1a0f19;}}
        QPushButton:disabled {{color:#988993;border-color:#655465;}}
        QPushButton#use:enabled {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #fff5ce,stop:.55 #ecb049,stop:1 #ffd993);color:#251322;border:1px solid #ffecbb;}}
        QScrollArea {{border:none;}} QSplitter::handle {{background:{trim};}}
        """.replace('#ffffff0a',bg))
        layout=QVBoxLayout(self)
        top=QHBoxLayout();layout.addLayout(top)
        mast=QLabel('57 Babies');mast.setObjectName('mast');top.addWidget(mast)
        self.volume=QComboBox();self.volume.addItems(['01   Portrait studies','02   B&W stencils'])
        top.addWidget(self.volume)
        self.title=QLineEdit(studio.project.name);self.title.setPlaceholderText('Poster title')
        self.title.setMaxLength(50);top.addWidget(self.title,1)
        def btn(row,name,fn):
            b=QPushButton(name);b.setAutoDefault(False);b.clicked.connect(fn);row.addWidget(b);return b
        self.zoom=QComboBox();self.zoom.addItems(['Whole poster','Fit width','150%','200%']);top.addWidget(self.zoom)
        self.reference=btn(top,'Original Banjo poster',self.redraw)
        self.reference.setCheckable(True);self.reference.setChecked(True)
        self.frame_btn=btn(top,'Frame photo',self.frame)
        self.reset=btn(top,'Reset frame',lambda:self.restart(self.source))
        split=QSplitter();layout.addWidget(split,1)
        self.scroll=QScrollArea();self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.board=Board();self.board.iced=iced;self.scroll.setWidget(self.board);split.addWidget(self.scroll)
        side=QWidget();side.setMinimumWidth(310);split.addWidget(side)
        split.setSizes([680,450])
        panel=QVBoxLayout(side)
        self.list=QComboBox();panel.addWidget(self.list)
        self.heading=QLabel();self.heading.setObjectName('style');panel.addWidget(self.heading)
        self.pic=QLabel();self.pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pic.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        self.pic.setMinimumHeight(130);panel.addWidget(self.pic,1)
        self.info=QLabel();self.info.setWordWrap(True);panel.addWidget(self.info)
        nav=QHBoxLayout();panel.addLayout(nav)
        btn(nav,'‹  Prev',lambda:self.choose((self.num-2)%57+1))
        self.star=btn(nav,'☆ Favorite',self.favorite)
        btn(nav,'Next  ›',lambda:self.choose(self.num%57+1))
        self.use=btn(panel,'Use in Studio',self.apply);self.use.setObjectName('use')
        self.single=btn(panel,'Save print PNG',self.save_image)
        self.sheet=btn(panel,'Save poster PNG',lambda:self.save_image(True))
        self.all=btn(panel,'Export all 57 · ZIP',lambda:self.export(False))
        self.favs=btn(panel,'Export favorites',lambda:self.export(True))
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        
        self.timer=QTimer(self);self.timer.setInterval(135);self.timer.timeout.connect(self.redraw)
        self.board.picked.connect(self.choose);self.volume.currentIndexChanged.connect(self.switch)
        self.list.activated.connect(lambda j:self.choose(j+1))
        self.title.textChanged.connect(self.schedule);self.zoom.currentIndexChanged.connect(self.resize_art)
        split.splitterMoved.connect(self.resize_art)
        self.restart(source)
    def frame(self):
        from .frame import frame
        im=frame(self,self.source,qt)
        if im is not None:self.restart(im)
    def restart(self,source):
        if hasattr(self,'worker'):
            self.shutdown()
            self.worker.event.disconnect(self.receive)
        self.cache.clear()
        self.failed=False
        self.worker=Worker(source);self.worker.event.connect(self.receive)
        self.switch();self.worker.start()
    def switch(self,*args):
        self.sign=-1 if self.volume.currentIndex() else 1
        self.board.mono=self.sign<0
        self.list.clear();self.list.addItems([label(self.sign*i) for i in range(1,58)])
        self.worker.wanted={self.sign*i for i in range(1,58)}-self.cache.keys()
        self.choose(1)
        for i in range(1,58):
            if self.sign*i in self.worker.wanted:self.worker.send('thumb',self.sign*i)
        self.redraw()
    def choose(self,i):
        if self.busy:return
        self.board.selected=self.num=i;self.board.update();self.list.setCurrentIndex(i-1)
        self.key=self.worker.current=i*self.sign
        self.heading.setText(label(self.key));self.full=None
        self.pic.setText('Rendering…')
        self.info.setText(MONO[i-1][1] if self.sign<0 else 'Illustrated filter   /   Full frame')
        self.worker.send('full',self.key);self.controls()
    def favorite(self):
        self.stars.symmetric_difference_update({str(self.key)})
        self.store.setValue('atlas57/stars',','.join(sorted(self.stars)))
        self.controls()
    def controls(self):
        ready=self.full is not None and not self.busy
        self.use.setEnabled(ready);self.single.setEnabled(ready)
        self.frame_btn.setEnabled(not self.busy);self.reset.setEnabled(not self.busy);self.volume.setEnabled(not self.busy);self.list.setEnabled(not self.busy)
        self.star.setText('★ Starred' if str(self.key) in self.stars else '☆ Favorite')
        self.star.setEnabled(not self.busy)
        count=sum(i*self.sign in self.cache for i in range(1,58))
        self.sheet.setEnabled(count==57 and not self.busy)
        self.all.setEnabled(not self.failed)
        self.all.setText('Cancel export' if self.busy else 'Export all 57 · ZIP')
        stars=len(self.selected())
        self.favs.setText(f'Export favorites · {stars}')
        self.favs.setEnabled(stars>0 and not self.busy and not self.failed)
        if not self.busy and not self.failed:self.status.setText(f'{count} / 57 proofs   •   Click a tile to render your photo in that style. Toggle Original Banjo poster to view your own proofs.')
    def selected(self):return [i*self.sign for i in range(1,58) if str(i*self.sign) in self.stars]
    def schedule(self,*args):
        if not self.timer.isActive():self.timer.start()
    def redraw(self):
        self.timer.stop()
        self.generated_art=poster(self.cache,self.title.text(),self.sign<0)
        self.reference.setEnabled(self.sign>0)
        self.art=self.generated_art
        if self.sign>0 and self.reference.isChecked():
            original=QImage(str(Path(__file__).with_name('original-poster.webp')))
            if not original.isNull():self.art=original.scaled(1600,3200,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
        self.resize_art()
    def resize_art(self,*args):
        if not hasattr(self,'art'):return
        vp=self.scroll.viewport()
        w=max(40,int([min(vp.width(),vp.height()/2),vp.width()-16,vp.width()*1.5,vp.width()*2][self.zoom.currentIndex()]))
        self.board.setFixedSize(w,2*w)
        self.board.setPixmap(QPixmap.fromImage(self.art).scaledToWidth(w,Qt.TransformationMode.SmoothTransformation))
        if self.full is not None:
            self.pic.setPixmap(QPixmap.fromImage(self.detail).scaled(self.pic.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    def resizeEvent(self,e):
        super().resizeEvent(e);QTimer.singleShot(0,self.resize_art)
    def receive(self,kind,data):
        if self.sender() != self.worker:return
        if kind=='thumb':
            i,im=data
            self.cache[i]=qt(im);self.schedule();self.controls()
        elif kind=='full':
            i,im=data
            if self.key==i:
                self.full=im;self.detail=qt(im);self.resize_art();self.controls()
        elif kind=='progress':self.status.setText('Writing prints  %s / %s'%data)
        elif kind in ('done','error'):
            self.busy=False;self.failed=kind=='error';self.controls();self.status.setText(data)
            if self.failed:self.pic.setText('Renderer unavailable')
    def apply(self):
        if self.full is None:return
        s=self.studio;s.project.change(self.full.copy());s.dirty=True
        s.reset_controls();s.sync();self.accept()
    def save_image(self,sheet=False):
        path,_=QFileDialog.getSaveFileName(self,'Save PNG','57-Babies.png' if sheet else label(self.key)+'.png','PNG (*.png)')
        if path:
            if sheet:self.redraw()
            ok=(self.generated_art if sheet else self.detail).save(path,'PNG')
            self.status.setText('Saved '+path if ok else 'Could not write '+path)
    def export(self,favorites):
        if self.busy:
            self.worker.cancel.set();return
        ids=self.selected() if favorites else [i*self.sign for i in range(1,58)]
        path,_=QFileDialog.getSaveFileName(self,'Export prints','57-Babies-'+('picks' if favorites else str(self.volume.currentIndex()+1))+'.zip','ZIP (*.zip)')
        if path:
            self.busy=True;self.controls();self.worker.cancel.clear()
            self.status.setText('Preparing export…');self.worker.send('pack',(ids,path))
    def shutdown(self):
        self.timer.stop();self.worker.stop.set();self.worker.cancel.set();self.worker.send('stop');self.worker.wait()

def show(studio):
    if studio.project.photo is None:studio.pick('photo')
    if studio.project.photo is None:return
    project=studio.project
    photo=project.generation_photo() if hasattr(project,'generation_photo') else project.photo.copy()
    d=Gallery(studio,photo,QApplication.instance().property('understudy_theme')=='george_foreman')
    try:d.exec()
    finally:d.shutdown();d.deleteLater()
