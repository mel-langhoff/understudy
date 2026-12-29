"""Icon Gold local reference gallery. One reference per job."""
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ITEMS={
 'lou':('Lou',True,'Preserve facial hair, hat contours, age lines and clothing seams where visible in image 1.'),
 'couple':('Couple',True,'Maintain individual expressions, overlaps, eyewear and accessories where present.'),
 'winter':('Winter Road',False,'Preserve the original horizon, perspective and depth. Simplify foliage into bold connected shapes.'),
 'merc':('Jamestown Mercantile',False,'Keep the original building geometry, perspective, windows and signage. Never import lettering from image 2.'),
 'banjo':('Banjo',False,'Keep the animal markings, eye shape and posture. Use tapered fur highlights. Never add a name or sign from image 2.'),
 'dylan':('Bob Dylan',True,'Keep the original hairstyle, gaze and expression. Use selective bold shadow shapes. Do not import the face from image 2.')}
def path(key):
    return str(ROOT/('personal_guide_'+key+'.png'))
def key_for(file):
    return next((k for k in ITEMS if file and Path(file)==Path(path(k))),None)
def direction(settings,text,default):
    if not settings.visual_style or not settings.portrait_guide:return text
    key=key_for(settings.portrait_guide)
    if not settings.portrait:
        note=settings.prompt_text.strip()
        text=('Create one pure black ink stencil on white of the photograph in image 1. '
              'Keep its composition. Use flowing contours and selective solid shadows. '
              'Image 2 guides line weight and negative space only. Never copy its subjects, objects or layout. ')
        if note and note!=default:text+=note+' '
    if key:text+=' '+ITEMS[key][2]
    return text

def select(host,key):
    host.six.setChecked(False)
    title,human,_=ITEMS[key]
    host.portrait.setChecked(human)
    host.guidance.setChecked(True)
    host.style_file=path(key)
    if key in ('winter','merc'):
        if not hasattr(host,'_scene_before'):host._scene_before=host.isolate.isChecked()
        host.isolate.setChecked(False)
    else:restore(host)
    host.style_button.setText('Custom stencil…')
    host.gallery.setText('Style guides · '+title)
    host.status.setText(title+' selected. '+('Background removal off for this scene.' if key in ('winter','merc') else 'Only one style example will be sent.'))
    host.frame_enabled()

def restore(host):
    if hasattr(host,'_scene_before'):
        host.isolate.setChecked(host._scene_before)
        del host._scene_before

def browse(host):
    from PySide6.QtWidgets import QDialog,QGridLayout,QToolButton,QPushButton
    from PySide6.QtCore import Qt,QSize
    from PySide6.QtGui import QIcon
    panel=QDialog(host);panel.setWindowTitle('Personal stencils')
    layout=QGridLayout(panel)
    size=min(185,host.screen().availableGeometry().height()//4,host.screen().availableGeometry().width()//5)
    def choose(key):
        select(host,key);panel.accept()
    for i,(key,(title,human,_)) in enumerate(ITEMS.items()):
        b=QToolButton();b.setText(title)
        b.setIcon(QIcon(path(key)));b.setIconSize(QSize(size,size))
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        b.setToolTip('Engraved portrait' if human else 'Standard mode')
        b.clicked.connect(lambda checked=False,key=key:choose(key))
        layout.addWidget(b,i//3,i%3)
    all_button=QPushButton("Use all six")
    def all_on():
        host.six.setChecked(True)
        panel.accept()
    all_button.clicked.connect(all_on);layout.addWidget(all_button,2,0,1,2)
    cancel=QPushButton("Cancel");cancel.clicked.connect(panel.reject);layout.addWidget(cancel,2,2)
    from .layout26 import scroll_dialog
    scroll_dialog(panel);panel.exec();panel.deleteLater()
