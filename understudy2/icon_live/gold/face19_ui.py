"""Face refinement dialog based on the existing Icon Gold revision workflow."""
import queue
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QComboBox, QProgressBar
from PIL import Image, ImageChops
from .ui10 import Detail, ROOT
from . import detail10 as core
from . import face19 as face

class LikenessDetail(Detail):
    def __init__(self,host):
        super().__init__(host)
        self.setWindowTitle('Icon Gold 24.0 · Facial likeness')
        self.faces.blockSignals(True);self.faces.clear();self.faces.addItem('Draw a box around a face')
        for i,box in enumerate(face.saved_faces(self.folder,host.record,self.base.size)):
            self.faces.addItem(f'Source face {i+1}',box)
        self.faces.blockSignals(False)
        self.faces.setToolTip('Includes saved source detections whether or not the drawing matched. Select manually if the detector missed a face.')
        self.go.setText('Refine selected face · 1 GPU pass')
        self.go.setToolTip('Draws one 512px crop from the original photograph with local Makeup guidance. No full-image generation.')
        self.manual.hide()
        self.mouth202=QComboBox()
        for label,mode in [("Mouth · follow photo automatically","auto"),("Mouth · closed lips","closed"),("Mouth · preserve original opening","preserve")]:
            self.mouth202.addItem(label,mode)
        self.mouth202.setToolTip("Choose how to retain the selected face's mouth opening; the rest of the artwork stays untouched.")
        self.layout().insertWidget(2,self.mouth202)
        self.message.setText('Choose a source face or drag around one face on the right. Keep the whole head in the crop. Review the source before rendering.')
        self.masks={};self.scores={};self.selected=set();self.note=''
        self.tools=QHBoxLayout()
        self.layout().insertLayout(3,self.tools)
        self.group=QComboBox()
        self.group.addItem('Suggested features','suggested')
        for label,k in [('Both eyes','eyes'),('Mouth / lips','lips'),('Nose','nose'),('Eyebrows','brows'),('All mapped features','all')]:
            self.group.addItem(label,k)
        self.group.setToolTip('Select a proposed mask from Makeup landmarks. You can also paint or erase manually.')
        self.apply_mask=QPushButton('Use feature mask');self.apply_mask.clicked.connect(self.use_mask)
        self.tools.addWidget(self.group);self.tools.addWidget(self.apply_mask)
        self.group.hide();self.apply_mask.hide()
        self.keep.setText('Keep selected detail')
        self.radius.setValue(18)
        self.radius.setToolTip('Brush radius in the 512px face crop.')
        self.dx.setToolTip('Move aligned face drawing horizontally in the 512px crop.')
        self.dy.setToolTip('Move aligned face drawing vertically in the 512px crop.')
        self.zoom.setToolTip('Resize face drawing around the crop center.')
        self.old=None
        self.progress19=QProgressBar()
        self.progress19.setRange(0,100);self.progress19.setValue(0)
        self.progress19.hide();self.layout().insertWidget(1,self.progress19)
        self.progress19.setToolTip('Overall local job progress, using real ComfyUI sampler events when available and estimated stage weights.')

    def pick(self,rect):
        try:self.box=face.box_for(rect,self.base.size)
        except ValueError as exc:
            self.box=None;self.message.setText(str(exc));self.go.setEnabled(False);return
        self.right.a=self.box[:2];self.right.b=self.box[2:];self.right.update()
        self.crop=core.sample(self.original,self.box,self.base.size)
        self.left.show_image(self.crop)
        self.go.setEnabled(True)
        self.message.setText('Confirm the original face on the left. The local render uses this crop. Original artwork stays untouched until Keep selected detail.')

    def start(self):
        if self.work or not self.box or self.detail is not None:return
        from ...babies57.jobs import Work
        seed=self.host.seed.value();mouth_mode=self.mouth202.currentData()
        self.old=self.base.crop(self.box).resize((face.SIZE,face.SIZE),Image.Resampling.BICUBIC)
        self.cancelled=False
        self.work=Work(lambda emit,cancel:face.redraw(ROOT,self.folder,self.crop,self.old,seed,emit,cancel,mouth_mode=mouth_mode))
        self.mouth202.setEnabled(False)
        self.faces.setEnabled(False);self.stop.setEnabled(True);self.go.setEnabled(False)
        self.progress19.setValue(0);self.progress19.show()
        self.work.start();self.timer.start(100);self.message.setText('Rendering local face detail…')

    def poll(self):
        while self.work:
            try:event=self.work.events.get_nowait()
            except queue.Empty:return
            if event[0]=='progress':
                message,n,total=event[1]
                if total:self.progress19.setValue(round(n*100/total))
                self.message.setText(message);continue
            _,data,error=event;self.timer.stop();self.work.join();self.work=None;self.stop.setEnabled(False)
            if error or self.cancelled:
                self.message.setText('Original kept. '+(error or 'Cancelled').splitlines()[0][:300])
                self.mouth202.setEnabled(True)
                self.progress19.hide();self.go.setEnabled(True);self.faces.setEnabled(True);return
            self.progress19.setValue(100)
            self.detail,self.job,self.masks,self.scores,self.note=data
            self.old=self.base.crop(self.box).resize((face.SIZE,face.SIZE),Image.Resampling.BICUBIC)
            self.mask=Image.new('L',(face.SIZE,face.SIZE));self.right.a=self.right.b=None
            self.controls.show();self.faces.hide();self.go.hide();self.stop.hide()
            self.group.setVisible(bool(self.masks));self.apply_mask.setVisible(bool(self.masks))
            self.left.show_image(self.crop.resize((face.SIZE,face.SIZE),Image.Resampling.LANCZOS))
            if any(v['suggested'] for v in self.scores.values()):self.use_mask()
            else:self.view.setCurrentIndex(1);self.refresh()
            self.message.setText(self.note+'  Choose a mask or paint over the areas to keep. Use Before and Painted result to compare. The 512px detail is saved for printing.')

    def use_mask(self):
        key=self.group.currentData()
        keys={'eyes':['left_eye','right_eye'],'brows':['left_brow','right_brow'],
              'suggested':[k for k,v in self.scores.items() if v['suggested']],
              'all':list(self.masks)}.get(key,[key])
        self.history=(self.history+[self.mask.copy()])[-25:]
        mask=Image.new('L',(face.SIZE,face.SIZE))
        for name in keys:
            if name in self.masks:mask=ImageChops.lighter(mask,self.masks[name])
        self.mask=mask
        self.view.setCurrentIndex(0);self.refresh()
        self.message.setText('Selected '+(', '.join(keys) or 'no recommended features')+'. Review the result or adjust the mask before keeping it.')

    def refresh(self,*args):
        if self.detail is None or self.old is None:return
        patch=core.position(self.detail,face.SIZE,*self.params())
        change=Image.composite(patch,self.old,face.soften(self.mask))
        mode=self.view.currentIndex()
        im=[change,patch,self.old,self.mask.convert('RGB')][mode]
        # Keep identical pixel dimensions for the brush and preview.
        if self.host.binary.isChecked() and mode!=3:
            im=im.convert('L').point(lambda x:255 if x>=self.host.threshold.value() else 0).convert('RGB')
        self.right.show_image(im)
        self.keep.setEnabled(bool(self.mask.getbbox()))
        self.undo.setEnabled(bool(self.history));self.clear.setEnabled(bool(self.mask.getbbox()))

    def commit(self):
        from PySide6.QtWidgets import QMessageBox
        try:
            patch=core.position(self.detail,face.SIZE,*self.params())
            image,dest=face.revision(self.folder,self.base,self.box,patch,self.mask,self.job,self.scores)
            self.host.change_detail(image,dest)
            self.accept()
        except Exception as exc:QMessageBox.warning(self,'Facial likeness',str(exc))

def preset(host):
    """Explicitly apply known good portrait values. Keep the user's crop choice."""
    host.subject18.setCurrentIndex(host.subject18.findData('Portraits'))
    host.guide18.setCurrentIndex(host.guide18.findData('02-Couple'))
    host.edge.setCurrentText('768')
    host.cfg.setValue(1.5);host.denoise.setValue(.88);host.strength.setValue(1.0);host.steps.setValue(20)
    host.ink_mode.setCurrentText('Intelligent ink');host.isolate.setChecked(True);host.lock_faces.setChecked(True)
    host.status.setText('Gold portrait settings loaded. Choose your preferred framing before Generate.')
