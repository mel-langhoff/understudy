"""Nominal base layout. Measurements are design estimates, not fabrication instructions."""
from dataclasses import dataclass
import csv
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QPainter,QColor,QPen
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,
    QDoubleSpinBox,QLabel,QPushButton,QFileDialog,QMessageBox)


@dataclass(frozen=True)
class Plan:
    width: float
    depth: float
    slot_width: float
    centers: tuple
    web: float


def calculate(scene, margin=.25, clearance=.01):
    if not .05<=margin<=2 or not 0<=clearance<=.1:
        raise ValueError('Invalid margin or clearance')
    slot=scene.thickness+clearance
    pitch=scene.thickness+scene.gap
    depth=2*margin+slot+(len(scene.panes)-1)*pitch
    centers=tuple(margin+slot/2+i*pitch for i in range(len(scene.panes)))
    return Plan(scene.width+2*margin,depth,slot,centers,scene.gap-clearance)


class Diagram(QWidget):
    def __init__(self,dialog):
        super().__init__()
        self.dialog=dialog
        self.setMinimumSize(410,300)

    def paintEvent(self,event):
        d=self.dialog
        plan=d.plan()
        with QPainter(self) as q:
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.fillRect(self.rect(),QColor('#080e17'))
            ratio=min((self.width()-120)/plan.width,(self.height()-64)/plan.depth)
            width,depth=plan.width*ratio,plan.depth*ratio
            x,y=(self.width()-width)/2,(self.height()-depth)/2
            q.fillRect(QRectF(x,y,width,depth),QColor('#996341'))
            for i,pos in enumerate(plan.centers,1):
                slot=QRectF(x+ratio*d.margin.value(),y+(pos-plan.slot_width/2)*ratio,
                             ratio*d.scene.width,plan.slot_width*ratio)
                q.fillRect(slot,QColor('#182632' if plan.web>0 else '#ac3f48'))
                q.setPen(QColor('#efcf98'))
                if plan.depth/len(plan.centers)*ratio>=14:
                    q.drawText(QPointF(x-24,y+pos*ratio+4),f'{i:02}')
            q.setPen(QColor('#ebce99'))
            q.drawText(QPointF(x,y-10),f'FRONT  ·  {plan.width:.3f} in')
            q.drawText(QPointF(x,y+depth+20),f'BACK  ·  Depth {plan.depth:.3f} in')


class BaseDialog(QDialog):
    def __init__(self,scene,parent=None):
        super().__init__(parent)
        self.scene=scene
        self.setWindowTitle('Base planner · Top view')
        self.resize(740,560)
        layout=QVBoxLayout(self)
        form=QFormLayout()
        layout.addLayout(form)
        self.margin=self.spin(form,'Perimeter margin (in)',.05,2,.25)
        self.clearance=self.spin(form,'Total slot clearance (in)',0,.1,.01)
        self.diagram=Diagram(self)
        layout.addWidget(self.diagram,1)
        self.summary=QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        note=QLabel('Nominal geometry only. Measure actual stock and test slot fit. Slot depth, LED channel and structural strength are not modeled.')
        note.setWordWrap(True)
        layout.addWidget(note)
        row=QHBoxLayout()
        layout.addLayout(row)
        b=QPushButton('Export measurements CSV')
        b.clicked.connect(self.save)
        row.addWidget(b)
        b=QPushButton('Close')
        b.clicked.connect(self.accept)
        row.addWidget(b)
        self.margin.valueChanged.connect(self.refresh)
        self.clearance.valueChanged.connect(self.refresh)
        self.refresh()

    def spin(self,form,label,lo,hi,value):
        w=QDoubleSpinBox()
        w.setDecimals(3)
        w.setRange(lo,hi)
        w.setSingleStep(.005)
        w.setValue(value)
        form.addRow(label,w)
        return w

    def plan(self):
        return calculate(self.scene,self.margin.value(),self.clearance.value())

    def refresh(self):
        p=self.plan()
        warning='  •  Slots overlap or touch; increase air gap or reduce clearance.' if len(p.centers)>1 and p.web<=0 else ''
        self.summary.setText(f'Base {p.width:.3f} × {p.depth:.3f} in  |  Slots {p.slot_width:.3f} in wide  |  Web {p.web:.3f} in'+warning)
        self.diagram.update()

    def save(self):
        fn,_=QFileDialog.getSaveFileName(self,'Save nominal slot layout','base-layout.csv','CSV (*.csv)')
        if not fn:
            return
        if not fn.lower().endswith('.csv'):
            fn+='.csv'
        p=self.plan()
        try:
            with open(fn,'w',newline='',encoding='utf-8-sig') as out:
                w=csv.writer(out)
                w.writerow(['nominal only','inches','verify fit and strength separately'])
                w.writerow(['base width',p.width])
                w.writerow(['base depth',p.depth])
                w.writerow(['slot width',p.slot_width])
                w.writerow(['web between slots',p.web])
                w.writerow(['pane','slot center from front edge'])
                for i,c in enumerate(p.centers,1):
                    w.writerow([i,f'{c:.5f}'])
        except OSError as exc:
            QMessageBox.warning(self,'Export',str(exc))
