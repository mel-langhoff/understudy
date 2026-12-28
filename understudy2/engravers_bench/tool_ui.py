"""Tool Chest editor; supports user-specified Dremel and other burrs."""
from dataclasses import replace
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QListWidget,
    QLineEdit,QComboBox,QDoubleSpinBox,QPlainTextEdit,QPushButton,QMessageBox,QWidget)
from . import inventory

def btn(layout,title,fn):
    w=QPushButton(title);w.clicked.connect(lambda checked=False:fn());w.setAutoDefault(False);layout.addWidget(w);return w

class ToolChest(QDialog):
    def __init__(self,parent,rows):
        super().__init__(parent);self.setWindowTitle("The Tool Chest");self.resize(760,540)
        self.rows=list(rows);self.result_rows=None
        outer=QVBoxLayout(self)
        text=QLabel("Your tapered set is preloaded. Add Dremel burrs using their marked or measured sizes. A measured contact width is optional.");text.setWordWrap(True);outer.addWidget(text)
        split=QHBoxLayout();outer.addLayout(split,1)
        left=QVBoxLayout();split.addLayout(left,1);self.list=QListWidget();left.addWidget(self.list,1)
        btn(left,"Add Dremel burr",self.add_dremel);btn(left,"Add other burr",self.add_other)
        btn(left,"Remove selected",self.remove);btn(left,"Restore missing pictured tapers",self.restore_defaults)
        panel=QWidget();f=QFormLayout(panel);split.addWidget(panel,2)
        self.name=QLineEdit();self.brand=QLineEdit();self.shape=QComboBox();self.shape.addItems(inventory.SHAPES)
        self.nominal=self.number();self.contact=self.number();self.shank=self.number()
        self.notes=QPlainTextEdit();self.notes.setMaximumHeight(100)
        for title,w in [("Name",self.name),("Brand",self.brand),("Shape",self.shape),
                         ("Nominal diameter",self.nominal),("Measured contact",self.contact),("Shank",self.shank),("Notes",self.notes)]:f.addRow(title,w)
        explain=QLabel("Unknown = not measured. For tapered tips, nominal head diameter is only an illustrative probe width. Calibrate on a practice piece and enter your measured mark width.");explain.setWordWrap(True);f.addRow(explain)
        self.form=panel
        footer=QHBoxLayout();outer.addLayout(footer);footer.addStretch()
        btn(footer,"Cancel",self.reject);save=btn(footer,"Save inventory",self.save_rows);save.setObjectName("primary")
        self._index=-1
        self.list.currentRowChanged.connect(self.select)
        self.refresh(0)
    def number(self):
        s=QDoubleSpinBox();s.setDecimals(3);s.setRange(0,100);s.setSingleStep(.1);s.setSuffix(" mm");s.setSpecialValueText("Unknown")
        return s
    def value(self,w):return w.value() if w.value()>0 else None
    def capture(self):
        if 0<=self._index<len(self.rows):
            old=self.rows[self._index]
            self.rows[self._index]=replace(old,name=self.name.text().strip(),brand=self.brand.text().strip(),
                       shape=self.shape.currentText(),nominal_mm=self.value(self.nominal),
                       contact_mm=self.value(self.contact),shank_mm=self.value(self.shank),notes=self.notes.toPlainText().strip())
    def refresh(self,index):
        self.list.blockSignals(True);self.list.clear()
        for r in self.rows:self.list.addItem(r.label)
        self._index=-1
        index=max(0,min(index,len(self.rows)-1)) if self.rows else -1
        self.list.setCurrentRow(index);self.list.blockSignals(False);self.select(index)
    def select(self,index):
        old=self._index
        try:self.capture()
        except ValueError as e:
            self.list.blockSignals(True);self.list.setCurrentRow(old);self.list.blockSignals(False)
            QMessageBox.warning(self,"Tool Chest",str(e));return
        if old>=0 and old<self.list.count():self.list.item(old).setText(self.rows[old].label)
        self._index=index;self.form.setEnabled(index>=0)
        if index<0:return
        r=self.rows[index];self.name.setText(r.name);self.brand.setText(r.brand);self.shape.setCurrentText(r.shape)
        for field,v in ((self.nominal,r.nominal_mm),(self.contact,r.contact_mm),(self.shank,r.shank_mm)):
            field.setValue(v or 0)
        self.notes.setPlainText(r.notes)
    def add(self,brand):
        try:
            self.capture();self.rows.append(inventory.new_burr("Dremel burr" if brand else "New burr",brand,"Other",None));self.refresh(len(self.rows)-1)
        except ValueError as e:QMessageBox.warning(self,"Tool Chest",str(e))
    def add_dremel(self):self.add("Dremel")
    def add_other(self):self.add("")
    def remove(self):
        if self._index>=0:
            i=self._index
            if QMessageBox.question(self,"Remove burr","Remove this burr from your inventory?")!=QMessageBox.StandardButton.Yes:return
            del self.rows[i];self.refresh(i)
    def restore_defaults(self):
        try:
            self.capture();ids={r.id for r in self.rows};self.rows.extend(r for r in inventory.defaults() if r.id not in ids);self.refresh(max(0,self._index))
        except ValueError as e:QMessageBox.warning(self,"Tool Chest",str(e))
    def save_rows(self):
        try:self.capture();self.result_rows=list(self.rows);self.accept()
        except ValueError as e:QMessageBox.warning(self,"Tool Chest",str(e))
