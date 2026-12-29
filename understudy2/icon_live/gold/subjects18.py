"""Subject-specific Icon Gold controls and workflow routing."""
from dataclasses import replace
from pathlib import Path

GROUPS = {
    'Photo only': (),
    'Portraits': ('01-Lou','02-Couple','06-Bob-Dylan','10-Brus'),
    'Animals': ('05-Banjo','09-Francis','11-Toppy','12-Marlee'),
    'Landscape': ('03-Winter-Road',),
    'Architecture': ('04-Jamestown-Mercantile',),
    'Botanicals': ('07-Bouquet',),
    'Insects': ('08-Butterfly',),
}
FULL = ('Photo only','Landscape','Architecture')
DIRECTIONS = {
    'Photo only': 'Follow the complete photograph, its viewpoint, shapes and spacing.',
    'Portraits': 'Retain every expression, gaze, proportion and accessory. Keep the cheeks open. Use tapered lids, source-appropriate eye highlights and accurate lip contours. Carve flowing highlights through solid hair.',
    'Animals': 'Keep the exact species, pose, markings, eyes and proportions. Simplify texture into directional tapered shapes.',
    'Landscape': 'Keep the entire landscape, skyline and terrain boundaries. Leave open sky. Group distant trees into broad connected masses with sparse white cuts. Reserve individual silhouettes for nearby trees. Avoid speckling.',
    'Architecture': 'Keep perspective, rooflines and the exact arrangement of openings. Use straight edges, connected cast shadows and sparse surface detail.',
    'Botanicals': 'Keep the flower silhouettes and branching stems. Separate overlapping petals with white gaps. Group leaves into strong shapes and simplify tiny interior textures.',
    'Insects': 'Follow the visible anatomy, wing silhouette, exact markings and vein paths. Retain fine antennae and clear white gaps between dark cells.',
}

from .refs27 import custom_path,custom_keys,label as guide_label

def keys_for(group):
    return (*GROUPS.get(group,()),*custom_keys(group))

def path_for(key):
    return custom_path(key) or (str(Path(__file__).resolve().with_name('subject18_'+key+'.png')) if key else '')

def validate(s):
    group=s.subject18
    if group not in GROUPS or s.portrait != (group=='Portraits') or getattr(s,'all_six',False):
        raise ValueError('Conflicting subject or portrait settings.')
    if s.visual_style != bool(s.portrait_guide) or s.portrait_guide not in ['',*map(path_for,keys_for(group))]:
        raise ValueError('This style guide does not belong to the selected subject.')
    if s.portrait_guide and not Path(s.portrait_guide).is_file():
        raise ValueError('Missing subject guide. Choose No guide or restore the PNG.')
    if (not s.portrait and s.auto_detail) or (group in FULL and ((s.remove_background and not s.manual_mask_sha) or s.auto_frame)):
        raise ValueError('Conflicting crop or facial processing settings.')

def direction(s):
    validate(s)
    guide=(' Image two demonstrates ink weight and negative space only. Ignore its objects, framing, lettering and scenery.' if s.visual_style else '')
    return ('Draw only what appears in image one. Preserve the composition and subject count. '
            +DIRECTIONS[s.subject18]+' Use pure black ink on white, smooth tapered edges, selective solid shadows and clear white openings. No gradients, hatching, added objects or decoration.'
            +guide+' '+s.prompt_text.strip()).strip()

def settings_for(h,base):
    group=h.subject18.currentData()
    if not group:return base
    guide=path_for(h.guide18.currentData())
    portrait=group=='Portraits'
    kw=dict(subject18=group,landscape=group=='Landscape' and not guide,
            portrait=portrait,portrait_guide=guide,visual_style=bool(guide),
            auto_detail=portrait and base.auto_detail,prompt_text=h.scene_note.text().strip())
    if hasattr(base,'all_six'):kw['all_six']=False
    if group in FULL:kw.update(remove_background=False,auto_frame=False)
    elif not portrait:kw['auto_frame']=base.auto_frame and base.remove_background
    return replace(base,**kw)

def sync(h,busy):
    group=h.subject18.currentData()
    manual=not group
    faces=manual or group=='Portraits'
    for k in ('portrait','gallery','reset_style','style_button','six','guidance','notes'):
        item=getattr(h,k,None)
        if item is not None:item.setVisible(manual)
    h.subject18.setEnabled(not busy)
    for item in (h.guide18,h.scene_note,h.preview18):
        item.setVisible(not manual)
        item.setEnabled(not busy)
    h.preview18.setVisible(not manual and bool(h.guide18.currentData()))
    h.guide18.setEnabled(not busy and bool(keys_for(group)))
    for item in (h.lock_faces,h.auto_detail):item.setVisible(faces)
    for item in (h.frame,h.isolate):item.setVisible(group not in FULL)
    if manual:
        h.frame_enabled()
    else:
        h.frame.setText('Close portrait crop' if faces else 'Frame subject')
        h.frame.setEnabled(not busy and (faces or h.isolate.isChecked()))
    if hasattr(h,"crop24"):
        from .crop24_ui import sync as sync_crop
        sync_crop(h,busy)
    if hasattr(h,"mask_btn25"):
        from .mask25_ui import sync as sync_mask
        sync_mask(h,busy)

def attach(h,layout):
    from PySide6.QtWidgets import QComboBox,QLabel,QLineEdit,QWidget,QGridLayout
    from PySide6.QtGui import QPixmap
    from PySide6.QtCore import Qt
    panel=QWidget()
    row=QGridLayout(panel)
    row.setContentsMargins(0,0,0,0)
    h.subject18=QComboBox()
    for group in GROUPS:h.subject18.addItem(group,group)
    h.subject18.addItem('Manual · previous controls','')
    h.subject18.setToolTip('Choose the subject yourself. Photo only, Landscape and Architecture default to the full frame. Manual restores previous controls.')
    h.guide18=QComboBox()
    h.guide18.setToolTip('One optional style example. Choose No guide for the closest connection to the original photo.')
    h.preview18=QLabel()
    h.preview18.setFixedSize(84,68)
    h.preview18.setAlignment(Qt.AlignmentFlag.AlignCenter)
    h.scene_note=QLineEdit()
    h.scene_note.setPlaceholderText('Optional directions for this subject')
    h.scene_note.setToolTip('Notes stay separate for each subject while this window is open.')
    row.addWidget(QLabel('Subject'),0,0)
    row.addWidget(h.subject18,0,1)
    row.addWidget(h.guide18,0,2)
    row.addWidget(h.preview18,0,3,2,1)
    row.addWidget(h.scene_note,1,0,1,3)
    layout.insertWidget(0,panel)
    saved={}
    active=[None]
    def preview(*_):
        path=path_for(h.guide18.currentData())
        h.preview18.setVisible(bool(path) and bool(h.subject18.currentData()))
        if path:
            h.preview18.setPixmap(QPixmap(path).scaled(84,68,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        else:h.preview18.setText('Photo only')
        h.preview18.setToolTip(path or 'Zero style references')
    def change(*_):
        if active[0]:saved[active[0]]=(h.guide18.currentData(),h.scene_note.text())
        group=active[0]=h.subject18.currentData()
        key_saved,note=saved.get(group,('',''))
        h.guide18.clear()
        h.guide18.addItem('No guide','')
        for key in keys_for(group):
            h.guide18.addItem(guide_label(key),key)
        h.guide18.setCurrentIndex(max(0,h.guide18.findData(key_saved)))
        h.scene_note.setText(note)
        sync(h,False)
        preview()
    h.reload_guides27=change
    h.subject18.currentIndexChanged.connect(change)
    h.guide18.currentIndexChanged.connect(preview)
    h.isolate.toggled.connect(lambda *_:sync(h,bool(h.work)) if h.subject18.currentData() else None)
    change()
