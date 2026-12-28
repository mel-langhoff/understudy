"""Physical engraving preparation, separate from the existing exact-size export."""
from pathlib import Path
from datetime import datetime
import csv
import numpy as np
import cv2
from PySide6.QtGui import QPdfWriter,QPainter,QPageSize,QImage,QPageLayout,QPen,QFont
from PySide6.QtCore import QMarginsF,QSizeF,QRectF,Qt
from .export import stencil

def statistics(im):
    ink=np.asarray(im.convert('L'))<128
    total=int(ink.sum())
    n,_,stats,_=cv2.connectedComponentsWithStats(ink.astype('uint8'),8)
    # Isolated marks less than 0.5 mm across at 300 DPI.
    small=(stats[1:,2]<=6)&(stats[1:,3]<=6)
    return dict(coverage=100*total/ink.size,marks=n-1,tiny=int(small.sum()),
                difficulty='Blank' if total==0 else 'Fine detail' if small.sum()>25 else 'Detailed' if n>100 else 'Standard')

def export(scene,folder,paper='Letter'):
    # Never scale the artwork to fit: larger panes get a custom larger sheet.
    folder=Path(folder)
    active=[(i,p) for i,p in enumerate(scene.panes,1) if p.visible]
    if not active:
        raise ValueError('Show at least one pane first.')
    w,h=(8.5,11.) if paper=='Letter' else (8.2677,11.6929)
    if scene.width>scene.height:
        w,h=h,w
    w=max(w,scene.width+1.5)
    h=max(h,scene.height+1.8)
    folder.mkdir(parents=True,exist_ok=False)
    pdf=QPdfWriter(str(folder/'registered-sheets.pdf'))
    pdf.setResolution(300)
    size=QPageSize(QSizeF(w,h),QPageSize.Unit.Inch,'Workbench',QPageSize.SizeMatchPolicy.ExactMatch)
    pdf.setPageLayout(QPageLayout(size,QPageLayout.Orientation.Portrait,QMarginsF(),QPageLayout.Unit.Inch))
    pdf.setTitle('Fourth Wall | Engraving workbench')
    p=QPainter()
    if not p.begin(pdf):
        raise OSError('Cannot write registered sheets')
    rows=[]
    try:
        for page,(idx,pane) in enumerate(active):
            if page and not pdf.newPage():
                raise OSError('Cannot add page')
            im=stencil(scene,pane)
            im.save(folder/f'pane-{idx:02}.png',dpi=(300,300))
            gray=im.convert('L')
            image=QImage(gray.tobytes(),gray.width,gray.height,gray.width,QImage.Format.Format_Grayscale8).copy()
            x=(pdf.width()-scene.width*300)/2
            y=(pdf.height()-scene.height*300)/2
            aw,ah=scene.width*300,scene.height*300
            p.setRenderHint(QPainter.RenderHint.LosslessImageRendering)
            p.drawImage(QRectF(x,y,aw,ah),image)
            p.setPen(QPen(Qt.GlobalColor.black,2))
            # Crop/registration marks are OUTSIDE the engraved rectangle.
            for cx,sx in [(x,-1),(x+aw,1)]:
                for cy,sy in [(y,-1),(y+ah,1)]:
                    p.drawLine(round(cx+sx*12),round(cy),round(cx+sx*60),round(cy))
                    p.drawLine(round(cx),round(cy+sy*12),round(cx),round(cy+sy*60))
                    mx,my=round(cx+sx*35),round(cy+sy*35)
                    p.drawLine(mx-10,my,mx+10,my)
                    p.drawLine(mx,my-10,mx,my+10)
            p.setFont(QFont('Arial',12))
            p.drawText(QRectF(x,y-178,aw,92),Qt.AlignmentFlag.AlignCenter,
                       f'PANE {idx:02}  /  {len(scene.panes):02}   •   {scene.width:g} × {scene.height:g} in')
            p.setFont(QFont('Arial',9))
            p.drawText(QRectF(x,y+ah+65,aw,65),Qt.AlignmentFlag.AlignCenter,
                       'Print actual size (100%) • FRONT view • Do not engrave registration marks')
            # One inch calibration bar below all artwork.
            ry=round(y+ah+155)
            rx=round((pdf.width()-300)/2)
            p.drawLine(rx,ry,rx+300,ry)
            for a in (rx,rx+300):
                p.drawLine(a,ry-10,a,ry+10)
            p.drawText(QRectF(rx,ry+13,300,45),Qt.AlignmentFlag.AlignCenter,'1 inch')
            rows.append(dict(pane=idx,name=pane.name,**statistics(im)))
    finally:
        p.end()
    with (folder/'engraving-order.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (folder/'assembly.txt').write_text(
        f'FRONT TO BACK — {scene.width:g} × {scene.height:g} inches\n'
        f'{len(scene.panes)} physical slots; {len(active)} printed templates.\n'
        'Print 100%; verify the one-inch calibration bar with a ruler.\n'
        'Use registration marks to align the paper; keep them off the actual engraving.\n'
        'Check mirroring for the face you plan to engrave on.\n'
        'Details flagged below are heuristic, not guarantees of tool feasibility.\n'
        +'\n'.join(f'{i:02}  {p.name}'+(' [hidden: no sheet]' if not p.visible else '') for i,p in enumerate(scene.panes,1)),encoding='utf8')
    return folder

def show(scene,parent):
    from PySide6.QtWidgets import (QDialog,QVBoxLayout,QTableWidget,QTableWidgetItem,
        QLabel,QPushButton,QComboBox,QFileDialog,QMessageBox,QHeaderView,QApplication)
    d=QDialog(parent)
    d.setWindowTitle('The Workbench / engraving preparation')
    d.resize(760,580)
    layout=QVBoxLayout(d)
    layout.addWidget(QLabel(f'{scene.width:g} × {scene.height:g} inches · {len(scene.panes)} physical panes · 300 DPI'))
    table=QTableWidget(len(scene.panes),6)
    table.setHorizontalHeaderLabels(['Pane','Name','Ink %','Marks','Tiny marks','Detail estimate'])
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    layout.addWidget(table)
    for i,p in enumerate(scene.panes):
        m=statistics(stencil(scene,p))
        vals=[str(i+1),p.name,f"{m['coverage']:.1f}",str(m['marks']),str(m['tiny']),m['difficulty'] if p.visible else 'Hidden']
        for j,v in enumerate(vals):
            table.setItem(i,j,QTableWidgetItem(v))
    layout.addWidget(QLabel('Tiny marks are isolated components ≤ 0.5 mm wide AND high. Inspect thin connected strokes separately.'))
    paper=QComboBox()
    paper.addItems(['Letter','A4'])
    layout.addWidget(paper)
    layout.addWidget(QLabel('Oversized artwork uses custom larger paper. Print at actual size with no fit-to-page scaling.'))
    b=QPushButton('Export numbered registration sheets…')
    layout.addWidget(b)
    def save():
        base=QFileDialog.getExistingDirectory(d,'Choose a parent folder')
        if not base:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            path=export(scene,Path(base)/datetime.now().strftime('Workbench-%Y%m%d-%H%M%S-%f'),paper.currentText())
        except Exception as e:
            QMessageBox.warning(d,'Export failed',str(e))
        else:
            QMessageBox.information(d,'Export complete',str(path))
        finally:
            QApplication.restoreOverrideCursor()
    b.clicked.connect(save)
    d.exec()
