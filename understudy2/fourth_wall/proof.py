from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QScrollArea,QFileDialog,QPushButton,QMessageBox
from PySide6.QtGui import QPixmap
from PySide6.QtCore import Qt
from PIL import Image,ImageDraw
import numpy as np
from PySide6.QtGui import QImage

def sheet(scene):
    w,h=map(round,(scene.width*(360/max(scene.width,scene.height)),scene.height*(360/max(scene.width,scene.height))))
    cols=min(5,len(scene.panes)+1)
    canvas=Image.new('RGB',((w+22)*cols,((len(scene.panes)+cols)//cols)*(h+48)),'#111c25')
    draw=ImageDraw.Draw(canvas)
    stack=np.zeros((h,w),'uint16')
    def tile(i,img,title):
        x=i%cols*(w+22)+11
        y=i//cols*(h+48)+9
        canvas.paste(img,(x,y))
        draw.text((x,y+h+6),title,fill='#efcb8a')
    for i,p in enumerate(scene.panes,1):
        mask=np.asarray(p.render(scene.width,scene.height,360/max(scene.width,scene.height)))>=128
        if p.visible:
            stack+=mask
        tile(i,Image.fromarray(np.uint8(~mask)*255),f'{i:02}  {mask.mean():.2%}'+(' hidden' if not p.visible else ''))
    rgb=np.full((h,w,3),255,'uint8')
    rgb[stack>0]=0
    rgb[stack>1]=[212,54,45]
    tile(0,Image.fromarray(rgb),'STACK')
    return canvas

def show(parent):
    d=QDialog(parent)
    d.resize(1000,680)
    d.setWindowTitle('Registration proof')
    layout=QVBoxLayout(d)
    layout.addWidget(QLabel('Visible stack first   /   Red marks overlapping ink at preview resolution. Percentages show pane coverage.'))
    scroll=QScrollArea()
    label=QLabel()
    im=sheet(parent.scene)
    pix=QPixmap.fromImage(QImage(im.tobytes(),*im.size,im.width*3,QImage.Format.Format_RGB888).copy())
    label.setPixmap(pix)
    scroll.setWidget(label)
    layout.addWidget(scroll)
    b=QPushButton('Save proof PNG')
    def save():
        path,_=QFileDialog.getSaveFileName(d,'Save proof','proof.png','PNG (*.png)')
        if path and not pix.save(path,'PNG'):
            QMessageBox.warning(d,'Save failed','Choose a writable folder.')
    b.clicked.connect(save)
    layout.addWidget(b)
    d.exec()
