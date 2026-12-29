"""Desktop Opening Night workspaces, shared by Electric Palace and Trap Barbie."""
import json, secrets, subprocess, tempfile, threading, shutil
from pathlib import Path
from dataclasses import replace
from PIL import Image, ImageOps
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton, QComboBox,
    QSpinBox, QDoubleSpinBox, QCheckBox, QListWidget, QPlainTextEdit, QLineEdit,
    QMessageBox, QFileDialog, QInputDialog, QDialogButtonBox, QWidget, QSplitter,
)
from . import VERSION
from . import models, production, review
from .finishing import Edit, LayerStack
from .queue import Queue
from .storage import home, write_json, read_json

def button(layout,text,callback):
    b=QPushButton(text)
    b.clicked.connect(callback)
    layout.addWidget(b)
    return b

def message(parent,title,exc):
    QMessageBox.warning(parent,title,str(exc))

def active(window, photo=False):
    s=window.current()
    if s is None or (s.project.photo is None if photo else s.preview is None):
        raise ValueError("Open a photograph first." if photo else "Generate or import a stencil first.")
    return s

def apply_result(studio,image):
    studio.project.change(image.copy())
    studio.dirty=True
    studio.reset_controls()
    studio.sync()

def open_model_manager(window):
    try:
        data=models.settings()
    except Exception as exc:
        QMessageBox.warning(window,"Models",str(exc)+"\nChoose an installed model to repair the settings.")
        data=models.DEFAULT.copy()
    d=QDialog(window); d.setWindowTitle("Backstage · Model rack"); d.resize(650,380)
    layout=QVBoxLayout(d); form=QFormLayout(); layout.addLayout(form)
    known=models.inventory()
    checkpoint=QComboBox(); checkpoint.addItems(["Use workflow default",*known["checkpoint"]])
    if data["checkpoint"] in known["checkpoint"]: checkpoint.setCurrentText(data["checkpoint"])
    lora=QComboBox(); lora.addItems(["No adapter",*known["lora"]])
    if data["lora"] in known["lora"]: lora.setCurrentText(data["lora"])
    strength=QDoubleSpinBox(); strength.setRange(0,1.5); strength.setSingleStep(.1); strength.setValue(data["strength"])
    steps=QSpinBox(); steps.setRange(1,50); steps.setValue(data["steps"])
    mp=QDoubleSpinBox(); mp.setRange(.1,1); mp.setSingleStep(.1); mp.setValue(data["megapixels"])
    for k,v in [("Diffusion checkpoint",checkpoint),("Optional FLUX.3 LoRA",lora),
                ("Adapter strength",strength),("Sampling steps",steps),("Megapixels",mp)]:
        form.addRow(k,v)
    note=QLabel("Choose only a LoRA specifically trained for FLUX.3 image klein. SD1.5, SDXL and FLUX.2 adapters are incompatible. A listed filename is not proof of compatibility. The default matches your current working workflow.")
    note.setWordWrap(True); layout.addWidget(note)
    status=QLabel(f"Local inventory: {len(known['checkpoint'])} FLUX.3 checkpoint(s), {len(known['lora'])} adapter file(s), {len(known['clip'])} text encoder(s), {len(known['vae'])} VAE(s).")
    status.setWordWrap(True); layout.addWidget(status)
    confirm=QCheckBox("I verified this adapter is compatible with FLUX.3 image klein")
    layout.addWidget(confirm)
    row=QHBoxLayout(); layout.addLayout(row)
    def import_adapter():
        if not confirm.isChecked():
            message(d,"Import LoRA","Confirm this is an adapter trained for FLUX.3 image klein first.");return
        path,_=QFileDialog.getOpenFileName(d,"Import trained LoRA","","Safetensors (*.safetensors)")
        if not path:return
        try:
            name=models.import_adapter(path)
            if lora.findText(name)<0:lora.addItem(name)
            lora.setCurrentText(name)
            status.setText("Imported local adapter. Compatibility still requires a real generation test.")
        except Exception as exc:message(d,"Import LoRA",exc)
    button(row,"Import trained LoRA…",import_adapter)
    button(row,"Cancel",d.reject)
    def save():
        try:
            if lora.currentIndex() and not confirm.isChecked():
                raise ValueError("Confirm adapter compatibility first.")
            models.save_settings(dict(checkpoint=checkpoint.currentText() if checkpoint.currentIndex() else "",
                lora=lora.currentText() if lora.currentIndex() else "",strength=strength.value(),
                steps=steps.value(),megapixels=mp.value()))
            d.accept()
        except Exception as exc: message(d,"Models",exc)
    button(row,"Apply to future generations",save)
    d.exec()

def joined(images, size=(780,850)):
    prepared=[ImageOps.contain(im.convert("RGB"),size,Image.Resampling.LANCZOS) for im in images]
    tw,th=size
    board=Image.new("RGB",(tw*len(images)+8*(len(images)-1),th),"#17202b")
    for i,im in enumerate(prepared):
        board.paste(im,(i*(tw+8)+(tw-im.width)//2,(th-im.height)//2))
    return board

def compare_dialog(parent, image_a, image_b, source=None, names=("Before","After")):
    from ..app import Canvas
    d=QDialog(parent); d.setWindowTitle("Screen test · Compare"); d.resize(1150,770)
    layout=QVBoxLayout(d)
    layout.addWidget(QLabel(f"{names[0]}      /      {names[1]}"))
    canvas=Canvas(""); layout.addWidget(canvas,1)
    mode=QComboBox(); mode.addItems(["Side by side · linked pan and zoom","A/B flicker","A only","B only"]); layout.addWidget(mode)
    timer=QTimer(d); timer.setInterval(650); state=[False]
    def refresh():
        timer.stop()
        if mode.currentIndex()==0: canvas.set_image(joined([image_a,image_b]))
        elif mode.currentIndex()==1:
            canvas.set_image(image_a); timer.start()
        else: canvas.set_image(image_a if mode.currentIndex()==2 else image_b)
    def flicker():
        state[0]=not state[0]
        # Keep the same zoom and center across flickers, even with variable inputs.
        if canvas.item is not None:
            from ..app import pixmap
            other=ImageOps.pad((image_b if state[0] else image_a).convert("RGB"),image_a.size,color="white")
            canvas.item.setPixmap(pixmap(other))
    timer.timeout.connect(flicker); mode.currentIndexChanged.connect(refresh)
    note=QLabel("Technical stencil checks: "+str(review.evaluate(image_b,source)["verdict"])+"  •  Likeness and aesthetic judgment remain yours.")
    note.setWordWrap(True); layout.addWidget(note)
    button(layout,"Close",d.accept)
    refresh(); d.exec(); timer.stop()

class FinishDialog(QDialog):
    def __init__(self, studio):
        super().__init__(studio)
        from ..app import Canvas
        from ..costumes.frame import Region
        from ..costumes.gallery import qt
        self.studio=studio
        self.stack=LayerStack(studio.preview)
        self.setWindowTitle("The Finishing Room"); self.resize(1200,760)
        layout=QVBoxLayout(self)
        info=QLabel("Drag a rectangle on the left; apply local ink adjustments or regenerate that crop with Backstage. Layers can be toggled, reordered or undone before applying.")
        info.setWordWrap(True); layout.addWidget(info)
        split=QSplitter(Qt.Orientation.Horizontal); layout.addWidget(split,1)
        left=QWidget(); lv=QVBoxLayout(left); lv.addWidget(QLabel("Select region"))
        thumb=self.stack.base.copy(); thumb.thumbnail((480,540))
        self.region=Region(qt(thumb)); self.thumb_size=thumb.size
        lv.addWidget(self.region,alignment=Qt.AlignmentFlag.AlignCenter)
        split.addWidget(left)
        self.canvas=Canvas(""); split.addWidget(self.canvas)
        panel=QWidget(); right=QVBoxLayout(panel); split.addWidget(panel)
        self.op=QComboBox(); self.op.addItems(["Threshold","Lighten","Darken","Thicken ink","Thin ink","Erase to white","Fill black","Clean speckles"])
        self.amount=QSpinBox(); right.addWidget(self.op); right.addWidget(self.amount)
        def setup_amount():
            op=self.op.currentText()
            ranges={"Threshold":(1,254,128),"Lighten":(100,200,125),"Darken":(10,100,75),
                    "Thicken ink":(1,5,1),"Thin ink":(1,5,1)}
            a,b,c=ranges.get(op,(0,0,0)); self.amount.setRange(a,b); self.amount.setValue(c)
            self.amount.setEnabled(a!=b)
        self.op.currentIndexChanged.connect(setup_amount); setup_amount()
        button(right,"Add edit layer",self.add)
        button(right,"AI redraw selected crop…",self.ai)
        right.addWidget(QLabel("Edit layers · top applied first"))
        self.list=QListWidget(); right.addWidget(self.list,1)
        for name,fn in [("Toggle selected",lambda:self.mutate("toggle")),
                        ("Move earlier",lambda:self.mutate("move",-1)),
                        ("Move later",lambda:self.mutate("move",1)),
                        ("Remove layer",lambda:self.mutate("remove")),
                        ("Undo layer action",lambda:self.mutate("undo")),
                        ("Redo layer action",lambda:self.mutate("redo"))]:
            button(right,name,fn)
        self.status=QLabel(""); self.status.setWordWrap(True); layout.addWidget(self.status)
        row=QHBoxLayout(); layout.addLayout(row)
        button(row,"Compare before / after",lambda:compare_dialog(self,self.stack.base,self.stack.render()))
        button(row,"Save layer session…",self.save_session)
        button(row,"Open layer session…",self.open_session)
        button(row,"Cancel",self.reject)
        button(row,"Apply to Studio",self.commit)
        self.refresh()

    def box(self):
        r=self.region.box.geometry()
        w,h=self.stack.base.size; tw,th=self.thumb_size
        return (max(0,round(r.left()*w/tw)),max(0,round(r.top()*h/th)),
                min(w,round((r.right()+1)*w/tw)),min(h,round((r.bottom()+1)*h/th)))

    def refresh(self,row=-1):
        self.list.clear()
        for layer in self.stack.layers:
            self.list.addItem(("✓ " if layer.enabled else "○ ")+layer.name)
        if row>=0: self.list.setCurrentRow(min(row,self.list.count()-1))
        self.canvas.set_image(self.stack.render())
        self.status.setText(f"{len(self.stack.layers)} edit layer(s) · original preserved until Apply")

    def add(self):
        try:
            self.stack.append(Edit(self.op.currentText(),self.box(),self.op.currentText(),self.amount.value()))
            self.refresh(len(self.stack.layers)-1)
        except Exception as exc: message(self,"Finishing Room",exc)

    def mutate(self,method,*args):
        i=self.list.currentRow()
        if method in ("undo","redo"): getattr(self.stack,method)()
        elif i<0: return
        else:
            j=getattr(self.stack,method)(i,*args)
            if method=="move": i=j
        self.refresh(max(0,i))

    def ai(self):
        from ..backstage_bridge import GenerationDialog
        try:
            box=self.box(); im=self.stack.render(); crop=im.crop(box)
            if min(crop.size)<32: raise ValueError("Select a region at least 32 pixels across.")
            notes,ok=QInputDialog.getMultiLineText(self,"AI regional correction","Describe the change to this crop. AI redraw can change details; inspect the seams and likeness before applying.")
            if not ok or not notes.strip(): return
            request=dict(mode="none",references=[],count=1,instructions=notes,
                guided_text="Redraw this selected crop of an existing engraving stencil. Preserve all geometry and silhouette at its borders. Pure black and white, no new objects. "+notes,
                fixed_seed=secrets.randbelow(2**31))
            d=GenerationDialog(self,crop,request)
            try:
                d.exec()
                if d.result_image is None:
                    self.status.setText(d.failure or "No new edit layer."); return
                patch=d.result_image.copy()
            finally: d.deleteLater()
            self.stack.append(Edit("AI: "+notes[:55],box,"AI replacement",patch=patch))
            self.refresh(len(self.stack.layers)-1)
        except Exception as exc: message(self,"AI regional correction",exc)

    def save_session(self):
        from .sessions import save
        p,_=QFileDialog.getSaveFileName(self,"Save layer session","","Finishing Room (*.finish)")
        if p:
            try: save(self.stack,Path(p if p.endswith(".finish") else p+".finish"))
            except Exception as exc: message(self,"Save session",exc)

    def open_session(self):
        from .sessions import load
        p,_=QFileDialog.getOpenFileName(self,"Open layer session","","Finishing Room (*.finish)")
        if p:
            try:
                candidate=load(p)
                # Opening a session can replace the working image only after approval.
                if candidate.base.size!=self.stack.base.size or candidate.base.tobytes()!=self.stack.base.tobytes():
                    raise ValueError("This session belongs to a different base stencil. Reopen that stencil first.")
                self.stack=candidate; self.refresh()
            except Exception as exc: message(self,"Open session",exc)

    def commit(self):
        apply_result(self.studio,self.stack.render()); self.accept()

def open_finish(window):
    try: FinishDialog(active(window)).exec()
    except Exception as exc: message(window,"Finishing Room",exc)

class QueueDialog(QDialog):
    def __init__(self,window):
        super().__init__(window); self.window=window
        self.queue=Queue(); self.queue.recover(); self.records=[]
        self.setWindowTitle("Backstage · Generation queue"); self.resize(870,650)
        layout=QVBoxLayout(self)
        note=QLabel("Jobs use snapshots of the active photo or selected files. Run pending jobs sequentially. Closing or stopping does not automatically interrupt another ComfyUI job.")
        note.setWordWrap(True); layout.addWidget(note)
        row=QHBoxLayout(); layout.addLayout(row)
        button(row,"Add current photo",self.add_active)
        button(row,"Add photograph files…",self.add_files)
        button(row,"Run next / pending",self.run)
        self.list=QListWidget(); layout.addWidget(self.list,1)
        self.detail=QPlainTextEdit(); self.detail.setReadOnly(True); self.detail.setMaximumHeight(170); layout.addWidget(self.detail)
        self.list.currentRowChanged.connect(self.selected)
        row=QHBoxLayout(); layout.addLayout(row)
        button(row,"Skip pending",lambda:self.update_job("cancel"))
        button(row,"Retry stopped",lambda:self.update_job("retry"))
        button(row,"Recover completed",self.recover)
        button(row,"Open result in new project",self.open_output)
        button(row,"Compare / review",self.compare)
        button(row,"Queue folder",lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.queue.root))))
        self.refresh()

    def refresh(self):
        i=self.list.currentRow(); self.records=self.queue.list()
        self.list.clear()
        for r in self.records:
            self.list.addItem(f"{r['status'].upper():12} · {r['name']} · {r['id'][:7]}")
        if self.records: self.list.setCurrentRow(max(0,min(i,len(self.records)-1)))

    def selection(self):
        i=self.list.currentRow()
        return self.records[i] if 0<=i<len(self.records) else None

    def selected(self,*args):
        self.detail.setPlainText(json.dumps(self.selection() or {},indent=2,ensure_ascii=False))

    def recipe(self):
        d=QDialog(self); d.setWindowTitle("Queue recipe"); layout=QFormLayout(d)
        mode=QComboBox(); mode.addItems(["Engraving stencil","Costume Department artwork"])
        style=QComboBox()
        from ..costumes.render import label
        style.addItems([label(i) for i in range(1,58)])
        notes=QPlainTextEdit(); notes.setPlaceholderText("Optional artistic instructions")
        count=QSpinBox(); count.setRange(1,12)
        layout.addRow("Job type",mode); layout.addRow("Costume style",style)
        layout.addRow("Directions",notes); layout.addRow("Takes per photo",count)
        mode.currentIndexChanged.connect(lambda:style.setEnabled(mode.currentIndex()==1)); style.setEnabled(False)
        b=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        b.accepted.connect(d.accept); b.rejected.connect(d.reject); layout.addRow(b)
        if d.exec()!=QDialog.DialogCode.Accepted:return None
        request=dict(mode="none",count=1,references=[],instructions=notes.toPlainText(),
                     model_options=models.settings())
        worker="stencil"
        if mode.currentIndex():
            from ..costumes.direction import compose
            request.update(mode="Artistic",style=style.currentText(),guided_text=compose(style.currentIndex()+1,"Artistic",notes.toPlainText()))
            worker="costume"
        return request,worker,count.value()

    def enqueue(self,photos):
        try:
            r=self.recipe()
            if r is None:return
            request,worker,n=r
            for name,im in photos:
                for i in range(n):
                    self.queue.add(im,f"{name} · take {i+1}",dict(request,fixed_seed=secrets.randbelow(2**31)),worker)
            self.refresh()
        except Exception as exc: message(self,"Queue",exc)

    def add_active(self):
        try:
            s=active(self.window,photo=True)
            self.enqueue([(s.project.name,s.project.generation_photo())])
        except Exception as exc: message(self,"Queue",exc)

    def add_files(self):
        paths,_=QFileDialog.getOpenFileNames(self,"Choose photos","","Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)")
        if paths:
            from ..core import load_image
            try:self.enqueue(( (Path(p).stem,load_image(p)) for p in paths))
            except Exception as exc: message(self,"Queue",exc)

    def update_job(self,method):
        r=self.selection()
        if r:
            if method=="retry" and r.get("prompt_id"):
                if QMessageBox.question(self,"Retry submitted job","This prompt already reached ComfyUI. Try Recover completed first. Retrying may create a duplicate generation. Continue?")!=QMessageBox.StandardButton.Yes:return
            try:getattr(self.queue,method)(r["id"]); self.refresh()
            except Exception as exc:message(self,"Queue",exc)

    def recover(self):
        from .queue import recover_result
        r=self.selection()
        if r:
            try: recover_result(self.queue,r["id"]);self.refresh()
            except Exception as exc: message(self,"Recover result",exc)

    def run(self):
        from ..backstage_bridge import GenerationDialog
        from ..core import load_image
        pending=[r for r in self.queue.list() if r["status"]=="queued"]
        if not pending:return
        answer=QMessageBox.question(self,"Run queue",f"Run {len(pending)} pending take(s) sequentially? A cancelled or failed take stops the queue.")
        if answer!=QMessageBox.StandardButton.Yes:return
        for r in pending:
            job=r["id"]; folder=self.queue.directory(job); d=None
            try:
                self.queue.save(job,status="running",message="Starting worker")
                self.refresh()
                q=self.queue
                class Capture(GenerationDialog):
                    def handle(self,line):
                        super().handle(line)
                        if self.prompt_id:
                            if getattr(self,"_recorded_prompt",None)!=self.prompt_id:
                                q.save(job,prompt_id=self.prompt_id,base_url=self.prompt_base)
                                self._recorded_prompt=self.prompt_id
                d=Capture(self,load_image(folder/"source.png"),r["request"])
                if r["worker"]=="costume":
                    d.script=Path(__file__).resolve().parents[1]/"costumes"/"ai_worker.py"
                d.exec()
                if d.result_image is None:
                    self.queue.save(job,status="cancelled" if d.cancelled else "failed",message=d.failure or "Stopped")
                    break
                img=d.result_image
                tmp=folder/"result.tmp.png"; img.save(tmp); tmp.replace(folder/"result.png")
                # Export completed batch image to accessible folder.
                import re
                output = Path.home() / "Documents" / "Understudy" / "Batch Output"
                output.mkdir(parents=True, exist_ok=True)
                name = re.sub(r"[^a-zA-Z0-9_-]+", "_", r["name"]).strip("_")
                destination = output / f"{name}_{job[:8]}.png"
                img.save(destination)

                self.queue.save(job,status="complete",message="Saved result",review=review.evaluate(img,load_image(folder/"source.png")),
                                prompt_id=d.prompt_id,worker_seed=d.sampler_seed)
            except Exception as exc:
                self.queue.save(job,status="failed",message=str(exc)); message(self,"Generation stopped",exc); break
            finally:
                if d is not None:d.deleteLater()
                self.refresh()

    def open_output(self):
        from ..core import Project,load_image
        r=self.selection()
        if r and r["status"]=="complete":
            try:
                path=self.queue.directory(r["id"])
                s=self.window.add_project(Project(r["name"],load_image(path/"source.png"),load_image(path/"result.png")))
                s.dirty=True
                self.accept()
            except Exception as exc:message(self,"Queue",exc)

    def compare(self):
        from ..core import load_image
        r=self.selection()
        if r and r["status"]=="complete":
            try:
                path=self.queue.directory(r["id"]); source=load_image(path/"source.png")
                compare_dialog(self,source,load_image(path/"result.png"),source,("Source","Result"))
            except Exception as exc:message(self,"Queue",exc)

def open_queue(window):
    try: QueueDialog(window).exec()
    except Exception as exc: message(window,"Generation queue",exc)

def director(window):
    try:s=active(window)
    except Exception as exc: message(window,"The Director",exc);return
    d=QDialog(window); d.setWindowTitle("The Director · Performance review");d.resize(840,620)
    layout=QVBoxLayout(d); summary=QLabel(""); summary.setWordWrap(True); layout.addWidget(summary)
    note=QLabel("Scores measure ink coverage, grayscale, color and near-copy similarity. They do not certify identity or artistic quality.")
    note.setWordWrap(True);layout.addWidget(note)
    info=QPlainTextEdit(); info.setReadOnly(True);layout.addWidget(info,1)
    report=review.evaluate(s.preview,s.project.generation_photo())
    summary.setText(f"{report['verdict']}  •  {report['score']}/100 technical score")
    info.setPlainText(json.dumps(report,indent=2))
    form=QFormLayout(); layout.addLayout(form)
    verdict=QComboBox(); verdict.addItems(["Unreviewed","Standing ovation.","A promising performance.","Back to rehearsal.","Not ready for the stage.","An artistic choice, apparently."])
    notes=QPlainTextEdit(); notes.setPlaceholderText("What worked? What should change? This is your own review, not AI training.")
    form.addRow("Your artistic verdict",verdict);form.addRow("Notes",notes)
    def save():
        import uuid
        try:
            path=home()/"reviews"/uuid.uuid4().hex
            path.mkdir(parents=True)
            s.preview.save(path/"result.png")
            if s.project.photo is not None:s.project.generation_photo().save(path/"source.png")
            write_json(path/"review.json",dict(project=s.project.name,technical=report,
                       artistic=verdict.currentText(),notes=notes.toPlainText()))
            summary.setText("Review saved locally. No model weights changed.")
        except Exception as exc:message(d,"Save review",exc)
    row=QHBoxLayout();layout.addLayout(row)
    button(row,"Compare source",lambda:compare_dialog(d,s.project.generation_photo(),s.preview,s.project.generation_photo(),("Source","Stencil")) if s.project.photo is not None else None)
    button(row,"Save review",save)
    button(row,"Review folder",lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(home()/"reviews"))) if (home()/"reviews").exists() else None)
    button(row,"Rank queue results…",lambda:rank_results(d))
    d.exec()

def rank_results(parent):
    rows=Queue().list()
    complete=[r for r in rows if r["status"]=="complete" and isinstance(r.get("review"),dict)]
    complete.sort(key=lambda r:r["review"]["score"],reverse=True)
    d=QDialog(parent);d.setWindowTitle("Technical ranking · Queue");d.resize(700,480)
    l=QVBoxLayout(d); items=QListWidget();l.addWidget(QLabel("Technical score only · artistic results may legitimately score low."));l.addWidget(items)
    for r in complete:items.addItem(f"{r['review']['score']:3}/100 · {r['name']} · {r['review']['verdict']}")
    def compare():
        from ..core import load_image
        selected=items.currentRow()
        if selected<0:return
        path=Queue().directory(complete[selected]["id"])
        try:compare_dialog(d,load_image(path/"source.png"),load_image(path/"result.png"),names=("Source","Result"))
        except Exception as exc:message(d,"Compare",exc)
    button(l,"Compare selected",compare);button(l,"Close",d.accept);d.exec()

def print_room(window):
    try:s=active(window)
    except Exception as exc:message(window,"Print Room",exc);return
    d=QDialog(window);d.setWindowTitle("Print Room · Actual-size templates")
    layout=QVBoxLayout(d);form=QFormLayout();layout.addLayout(form)
    w=QDoubleSpinBox();h=QDoubleSpinBox()
    for control in (w,h):control.setRange(1,30);control.setDecimals(2);control.setSuffix(" in")
    width,height=map(float,s.sizebox.currentText().split(" × "));w.setValue(width);h.setValue(height)
    paper=QComboBox();paper.addItems(["US Letter","US Letter landscape","A4","A4 landscape"])
    dpi=QComboBox();dpi.addItems(["300","150"])
    mirror=QCheckBox("Mirror artwork for transfer");reg=QCheckBox("Registration marks");reg.setChecked(True)
    for title,control in [("Artwork width",w),("Artwork height",h),("Printer paper",paper),("DPI",dpi)]:
        form.addRow(title,control)
    layout.addWidget(mirror);layout.addWidget(reg)
    note=QLabel("Large designs tile across overlapping pages. Print at Actual size / 100%, not Fit to page. Margins 0.35 in, overlap 0.25 in.")
    note.setWordWrap(True);layout.addWidget(note)
    def export():
        try:
            path,_=QFileDialog.getSaveFileName(d,"Save tiled PDF",s.project.name+".pdf","PDF (*.pdf)")
            if not path:return
            p=[(8.5,11),(11,8.5),(8.2677,11.6929),(11.6929,8.2677)][paper.currentIndex()]
            n=production.export(s.preview,path if path.lower().endswith(".pdf") else path+".pdf",w.value(),h.value(),paper=p,dpi=int(dpi.currentText()),mirror=mirror.isChecked(),registration=reg.isChecked())
            QMessageBox.information(d,"Print Room",f"Saved {n} actual-size PDF page(s).")
        except Exception as exc:message(d,"Print Room",exc)
    button(layout,"Export print-ready PDF",export);button(layout,"Close",d.reject);d.exec()

def fourth_wall(window, source="photo"):
    root=Path(__file__).resolve().parents[3]/"fourth_wall"
    try:
        python=next((p for p in [root/".venv/Scripts/python.exe",root/".venv/bin/python"] if p.is_file()),None)
        if python is None:raise FileNotFoundError("Fourth Wall environment is not installed in the sibling fourth_wall repository.")
        args=[str(python),"-m","fourth_wall"]
        folder=None
        if source:
            s=active(window,photo=source=="photo")
            im=s.project.generation_photo() if source=="photo" else s.preview
            handoffs=home()/"fourth-wall-handoffs";handoffs.mkdir(parents=True,exist_ok=True)
            folder=Path(tempfile.mkdtemp(prefix="handoff-",dir=handoffs))
            path=folder/"source.png"
            if source=="stencil":
                stencil=s.preview
                photo=s.project.generation_photo()
                if photo is not None and abs((photo.width/photo.height)/(stencil.width/stencil.height)-1)<=.02:
                    ans=QMessageBox.question(window,"Fourth Wall","Use the source photo for depth and the current stencil for linework? Choose Yes only if both have the same framing. No uses the stencil for both.")
                    im=photo if ans==QMessageBox.StandardButton.Yes else stencil
                else: im=stencil
                stencil_path=folder/"stencil.png";stencil.save(stencil_path)
                im.save(path);args+=["--photo",str(path),"--stencil",str(stencil_path)]
            else:
                im.save(path);args+=["--photo",str(path)]
        try: proc=subprocess.Popen(args,cwd=root)
        except Exception:
            if folder is not None:shutil.rmtree(folder,ignore_errors=True)
            raise
        if folder is not None:
            def cleanup():
                proc.wait();shutil.rmtree(folder,ignore_errors=True)
            threading.Thread(target=cleanup,daemon=True).start()
    except Exception as exc:message(window,"Fourth Wall",exc)

def install(window):
    menu=window.menuBar().addMenu("Opening Night")
    for title,fn in [
        ("Finishing Room…",lambda:open_finish(window)),
        ("Generation queue…",lambda:open_queue(window)),
        ("Model rack / trained LoRA…",lambda:open_model_manager(window)),
        ("The Director · review…",lambda:director(window)),
        ("Technical ranking…",lambda:rank_results(window)),
        ("Print Room · tiled PDF…",lambda:print_room(window)),
        ("Compare source & stencil…",lambda:compare_current(window))]:
        menu.addAction(title).triggered.connect(fn)
    wall=window.menuBar().addMenu("Fourth Wall")
    wall.addAction("Send current photograph").triggered.connect(lambda:fourth_wall(window,"photo"))
    wall.addAction("Send working stencil + depth source").triggered.connect(lambda:fourth_wall(window,"stencil"))
    wall.addAction("Open Fourth Wall").triggered.connect(lambda:fourth_wall(window,None))

def compare_current(window):
    try:
        s=active(window);active(window,photo=True)
        compare_dialog(window,s.project.generation_photo(),s.preview,s.project.generation_photo(),("Source","Stencil"))
    except Exception as exc:message(window,"Compare",exc)
