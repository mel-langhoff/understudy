"""Opt-in v27 tools. Original v26.1 settings and jobs remain the source of truth."""
from pathlib import Path
from dataclasses import asdict
from PIL import Image, ImageOps, ImageDraw
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QPixmap,QIcon
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QLabel,
    QPushButton,QComboBox,QCheckBox,QLineEdit,QListWidget,QListWidgetItem,
    QFileDialog,QInputDialog,QMessageBox,QSpinBox,QDoubleSpinBox,QTextEdit)
from . import review27 as core
from .refs27 import label,import_reference
from .subjects18 import keys_for,path_for
from .layout26 import scroll_dialog
from .crop24_ui import CropCanvas
from ..ui import Preview
from .dialog import ROOT

def msg(h,title,fn):
    try:return fn()
    except Exception as e:QMessageBox.warning(h,title,str(e))
def lab(text):
    l=QLabel(text);l.setWordWrap(True);return l
def button(layout,title,fn):
    b=QPushButton(title);b.clicked.connect(fn);layout.addWidget(b);return b
def menu_dialog(h,title):
    d=QDialog(h);d.setWindowTitle('Icon Gold 27.0 · '+title)
    v=QVBoxLayout(d);d.resize(860,650);return d,v
def show(d):
    scroll_dialog(d);return d.exec()
def select(combo,data):
    index=combo.findData(data)
    if index<0:raise ValueError('Unavailable option: '+str(data))
    combo.setCurrentIndex(index)
def picture(layout,title,im=None):
    v=QVBoxLayout();layout.addLayout(v,1);v.addWidget(lab(title))
    p=Preview(title);p.setMinimumSize(225,300);v.addWidget(p,1)
    if im is not None:p.set_image(im)
    return p
def set_art(p,path):
    with Image.open(path) as im:p.set_image(ImageOps.contain(im.convert('RGB'),(1200,1200)))
def note(h,t):
    w=h.scene_note
    old=w.text().strip()
    new=(old+' '+t).strip() if t not in old else old
    if len(new)>12000:raise ValueError('Directions exceed 12000 characters.')
    w.setText(new)
    h.status.setText('Optional source directions added. Review before generating.')
def recipe_description(h,s):
    guide=Path(s.portrait_guide).stem if s.portrait_guide else ''
    g=label(h.guide18.currentData()) if s.subject18 and guide else (Path(s.portrait_guide).name if guide else 'None' if not s.visual_style else 'Legacy guide')
    bg='Edited mask' if s.manual_mask_sha else 'Automatic removal' if s.remove_background else 'Keep background'
    return (("Portrait 29 | " if getattr(s,"portrait29",False) else "")+f"{s.subject18 or 'Manual'} | Reference: {g} | {bg}\n"
            f"Crop: {h.crop24.currentText()} | {s.art17} | {s.edge}px | Seed {s.seed}\n"
            f"Denoise {s.denoise:.2f} · Strength {s.strength:.2f} · CFG {s.cfg:.2f} · {s.steps} steps | Threshold {h.threshold.value()}\n"
            +"Face correction: "+('on' if (s.portrait or not s.subject18) and h.lock_faces.isChecked() else 'off')
            +" | Extra GPU refinement: "+('enabled' if s.auto_detail else 'off')+
            (" | Extra directions set" if s.prompt_text else ""))
def confirm_preflight(h,s):
    s.validate()
    text=recipe_description(h,s)
    if s.prompt_text:text+='\n\nExtra directions:\n'+s.prompt_text
    return QMessageBox.question(h,'Review generation',text+'\n\nGenerate with these settings?')==QMessageBox.StandardButton.Yes
def gallery(h):
    group=h.subject18.currentData()
    if not group or group=='Photo only':raise ValueError('Select Portraits, Animals or another subject category first.')
    d,v=menu_dialog(h,'Reference gallery')
    v.addWidget(lab(group+' · Select a style example, not a replacement subject.'))
    search=QLineEdit();search.setPlaceholderText('Find a reference by name');v.addWidget(search)
    r=QHBoxLayout();v.addLayout(r)
    lst=QListWidget();lst.setIconSize(QSize(64,64));r.addWidget(lst,1)
    p=picture(r,'Selected reference')
    def reload(current=''):
        lst.clear()
        for key in ('',*keys_for(group)):
            item=QListWidgetItem(label(key));item.setData(Qt.ItemDataRole.UserRole,key)
            if key:item.setIcon(QIcon(QPixmap(path_for(key)).scaled(64,64,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)))
            lst.addItem(item)
            if key==current:lst.setCurrentItem(item)
    def preview(*_):
        item=lst.currentItem();key=item.data(Qt.ItemDataRole.UserRole) if item else ''
        if key:set_art(p,path_for(key))
        else:p.set_image(None);p.setText('No reference image')
    def use():
        if lst.currentItem():select(h.guide18,lst.currentItem().data(Qt.ItemDataRole.UserRole));d.accept()
    def add():
        path,_=QFileDialog.getOpenFileName(d,'Import stencil reference','','Image (*.png *.webp *.jpg *.jpeg *.bmp)')
        if not path:return
        name,ok=QInputDialog.getText(d,'Reference name','Display name:',text=Path(path).stem)
        if ok:
            def do():
                key=import_reference(group,path,name);h.reload_guides27();search.clear();reload(key)
                # Import does not change active settings until Use is clicked.
            msg(d,'Import reference',do)
    lst.currentItemChanged.connect(lambda *_:msg(d,'Reference preview',preview))
    def filter_items(query):
        for i in range(lst.count()):
            item=lst.item(i);item.setHidden(query.lower() not in item.text().lower())
    search.textChanged.connect(filter_items)
    reload(h.guide18.currentData())
    button(v,'Import your own stencil…',add);button(v,'Use selected reference',lambda:msg(d,'Reference',use))
    button(v,'Cancel',d.reject);show(d)
def suggest(h):
    # Existing face-map preview may contain evidence. No new classifier/model
    # and no class inferred from absence of a face.
    d,v=menu_dialog(h,'Choose the subject')
    c=getattr(h,'crop_cache24',None)
    detected=len(c.face_boxes) if c else 0
    v.addWidget(lab(f'Existing crop preview detected {detected} human face(s). Portraits may be appropriate; confirm the category.' if detected else 'No verified face detection available. Choose what the picture contains; a missing face is not evidence of an animal.'))
    p=Preview('Source photo');p.setMinimumHeight(280);p.set_image(ImageOps.contain(h.source,(700,700)));v.addWidget(p)
    combo=QComboBox()
    from .subjects18 import GROUPS
    hints={'Portraits':'People / couples / families','Animals':'Pets / wildlife','Landscape':'Scenery','Architecture':'Buildings','Botanicals':'Flowers / foliage','Insects':'Butterflies / insects','Photo only':'Whole photo / mixed scene'}
    for k in GROUPS:combo.addItem(k+' — '+hints[k],k)
    select(combo,'Portraits' if detected else h.subject18.currentData() or 'Photo only')
    v.addWidget(combo)
    button(v,'Use this subject',lambda:(select(h.subject18,combo.currentData()),d.accept()))
    button(v,'Cancel',d.reject);show(d)
def fidelity(h):
    if not h.subject18.currentData():raise ValueError('Choose a named subject category to add directions.')
    d,v=menu_dialog(h,'Source fidelity directions')
    v.addWidget(lab('Optional instructions for the next generation, not hard locks. Select the details you want checked.'))
    options=[
      ('Lettering and signs','Keep all original visible lettering, spelling and sign shapes; no added letters.'),
      ('Accessories','Retain original glasses, jewelry, hats, collars, bandanas and other visible accessories.'),
      ('Expression','Preserve the exact original gaze, mouth opening, facial asymmetry and expression.'),
      ('Coat / hair','Keep the actual breed appearance, fur length, coat markings and hair direction; do not add long fur.'),
      ('Style-reference leakage','Use the style example only for ink/white-space balance. Never borrow its anatomy, facial expression, objects, patterns or pose.')]
    checks=[]
    for title,t in options:
        c=QCheckBox(title);v.addWidget(c);checks.append((c,t))
    button(v,'Append selected directions',lambda:msg(d,'Directions',lambda:(note(h,' '.join(t for c,t in checks if c.isChecked())),d.accept())))
    button(v,'Cancel',d.reject);show(d)
def protect(h):
    if not h.subject18.currentData():raise ValueError('Choose a named subject category first.')
    d,v=menu_dialog(h,'Mark important source features')
    v.addWidget(lab('Drag a rectangle around a feature, name it, and add its preservation direction. Coordinates are advisory original-photo locations; they do not lock pixels or guarantee AI lettering.'))
    canvas=CropCanvas(h.source,lambda *_:None);canvas.editable=True;v.addWidget(canvas,1)
    kind=QComboBox();kind.addItems(['lettering','accessory','expression','coat markings','other feature']);v.addWidget(kind)
    description=QLineEdit();description.setPlaceholderText('e.g. wooden Banjo sign, both nostrils, closed mouth');v.addWidget(description)
    def append():
        from .crop24 import valid_box
        if not valid_box(canvas.box,h.source.size) or not description.text().strip():raise ValueError('Mark a region and describe its feature.')
        note(h,core.marked_direction(kind.currentText(),description.text(),canvas.box,h.source.size))
        description.clear();canvas.box=None;canvas.update()
    button(v,'Add marked feature direction',lambda:msg(d,'Marked feature',append))
    button(v,'Done',d.accept);show(d)
def inspect_background(h):
    d,v=menu_dialog(h,'Inspect background')
    r=QHBoxLayout();v.addLayout(r)
    picture(r,'Original',ImageOps.contain(h.source,(1000,1000)))
    s=h.current_settings24()
    if s.manual_mask_sha:
        from .mask25 import composite
        photo,mask,meta=composite(h.source,h.manual_mask25,s.manual_mask_sha)
        caption='Edited mask · '+f"{meta['coverage']:.1%} retained."
    else:
        from .crop24 import analysis_key
        c=getattr(h,'crop_cache24',None)
        if c is None or c.key!=analysis_key(h.source,s) or c.matte is None:
            raise ValueError('No matching mask preview yet. Use Preview / draw crop or Edge finder first.')
        photo=c.photo;mask=c.matte;caption='Current automatic mask preview.'
    picture(r,'Cutout to inspect',ImageOps.contain(photo,(1000,1000)))
    v.addWidget(lab(caption+' Check collar, fur, paws, hat, lettering, holes and leftover clutter around the silhouette. Nothing is automatically erased.'))
    button(v,'Edit mask…',lambda:(d.accept()))
    button(v,'Close',d.reject)
    accepted=show(d)==QDialog.DialogCode.Accepted
    if accepted:h.mask_btn25.click()
def proof_data(h):
    return {'threshold':h.threshold.value(),'binary':h.binary.isChecked(),'face_detail':h.face_detail23.value(),'face_lock':h.lock_faces.isChecked()}
def save(h,favorite=False):
    if favorite and not h.record:raise ValueError('Generate a take first.')
    name,ok=QInputDialog.getText(h,'Save recipe / favorite','Name:')
    if not ok or not name.strip():return
    if favorite:
        s=dict(h.record['settings'])
        p={'threshold':h.record.get('threshold',128),'binary':True,'face_detail':h.record.get('face_detail27',70),'face_lock':h.record.get('face_lock27',bool(s.get('portrait')))}
        folder=h.record['folder']
    else:
        current=h.current_settings24();current.validate()
        if not current.subject18:raise ValueError('Choose a named subject category to save a reusable recipe.')
        s=asdict(current);p=proof_data(h);folder=None
    core.save_recipe(ROOT,name,s,p,folder);h.status.setText('Saved recipe locally. No generation started.')
def apply_recipe(h,s,p):
    # Preflight missing category/guide and ranges before moving any controls.
    group=s.get('subject18','')
    if not group:raise ValueError('Legacy Manual recipes cannot be applied automatically; choose a named subject.')
    from .subjects18 import GROUPS
    if group not in GROUPS:raise ValueError('Unknown recipe subject.')
    gp=s.get('portrait_guide','')
    key=''
    if gp:
        stem=Path(gp.replace('\\','/')).stem
        key=next((k for k in keys_for(group) if Path(path_for(k)).stem==stem),'')
        if not key:raise ValueError('Recipe reference is not installed: '+stem)
    mode=s.get('crop_mode','original')
    fallback=mode=='manual' or mode in ('head','close') and group!='Portraits'
    if fallback:mode='original'
    for name in ('edge','art17'):
        value=str(s[name]);c=h.edge if name=='edge' else h.ink_mode
        if c.findText(value)<0:raise ValueError('Unavailable recipe '+name)
    for name in ('seed','strength','denoise','cfg','steps'):
        c=getattr(h,name);value=s[name]
        if type(value) not in (float,int) or not c.minimum()<=value<=c.maximum():raise ValueError('Invalid recipe '+name)
    from .crop24 import MODES
    if mode not in {k for _,k in MODES}:raise ValueError('Unknown recipe crop')
    select(h.subject18,group);select(h.guide18,key);select(h.crop24,mode)
    if hasattr(h,"portrait29"):h.portrait29.setChecked(bool(s.get("portrait29",False)) and group=="Portraits")
    h.scene_note.setText(str(s.get('prompt_text','')))
    h.edge.setCurrentText(str(s['edge']));h.ink_mode.setCurrentText(s['art17'])
    for name in ('seed','strength','denoise','cfg','steps'):getattr(h,name).setValue(s[name])
    select(h.mouth202,s.get('mouth_mode','auto'))
    if not getattr(h,'manual_mask25',None):h.isolate.setChecked(bool(s.get('remove_background')))
    h.frame.setChecked(bool(s.get('auto_frame')))
    h.lock_faces.setChecked(bool(p.get('face_lock',group=='Portraits')))
    h.auto_detail.setChecked(bool(s.get('auto_detail')))
    h.threshold.setValue(int(p.get('threshold',128)));h.binary.setChecked(bool(p.get('binary',True)))
    h.face_detail23.setValue(int(p.get('face_detail',70)))
    h.status.setText('Recipe loaded, not generated. Manual crops must be redrawn; any current edited mask stays in place.' if fallback or s.get('manual_mask_sha') or getattr(h,'manual_mask25',None) else 'Recipe loaded; review settings before generating.')
    sync(h)
def recipe_list(h):
    data=core.list_recipes(ROOT)
    if not data:raise ValueError('Save a recipe first.')
    d,v=menu_dialog(h,'Saved recipes')
    lst=QListWidget();v.addWidget(lst)
    for r in data:lst.addItem(('★ ' if r.get('favorite') else '')+r['name'])
    lst.setCurrentRow(0)
    def apply():
        i=lst.currentRow()
        if i>=0:apply_recipe(h,data[i]['settings'],data[i]['proof']);d.accept()
    button(v,'Load selected recipe (no generation)',lambda:msg(d,'Recipe',apply))
    button(v,'Cancel',d.reject);show(d)
def compare(h):
    runs=core.takes(ROOT)
    if not runs:raise ValueError('No completed takes saved.')
    favorites={Path(r['favorite']).name for r in core.list_recipes(ROOT) if isinstance(r.get('favorite'),str)}
    d,v=menu_dialog(h,'Compare saved takes')
    v.addWidget(lab('Saved generation proofs, not unsaved preview changes. ★ = favorite. Select two takes.'))
    sides=QHBoxLayout();v.addLayout(sides)
    for side in range(2):
        pane=QWidget();l=QVBoxLayout(pane);sides.addWidget(pane,1);cb=QComboBox();l.addWidget(cb)
        for i,r in enumerate(runs):
            folder=Path(r['local_folder']);s=r.get('settings',{})
            cb.addItem(('★ ' if folder.name in favorites else '')+folder.name+' · '+str(s.get('subject18') or 'Manual'),i)
        p=Preview('Saved proof');p.setMinimumSize(240,340);l.addWidget(p,1);info=lab('');l.addWidget(info)
        def load(*_,c=cb,view=p,info=info):
            r=runs[c.currentData()];s=r.get('settings',{});set_art(view,Path(r['local_folder'])/'proof.png')
            info.setText(f"{s.get('edge')}px | {s.get('art17')} | denoise {s.get('denoise')} | seed {s.get('seed')}\nReference: {Path(str(s.get('portrait_guide','')).replace(chr(92),'/')).name or 'None'}")
        def use(*_,c=cb):
            r=runs[c.currentData()];s=r['settings']
            msg(d,'Load take settings',lambda:(apply_recipe(h,s,{'threshold':r.get('threshold',128),'face_detail':r.get('face_detail27',70),'face_lock':r.get('face_lock27',s.get('portrait',False))}),d.accept()))
        cb.currentIndexChanged.connect(lambda *a,f=load:msg(d,'Saved proof',f))
        cb.setCurrentIndex(min(side,len(runs)-1));load()
        button(l,'Use these settings',use)
    button(v,'Close',d.reject);show(d)
def local_ink(h):
    if h.raw is None or h.record is None or h.bypass.isChecked():raise ValueError('Generate or reopen an editable take first.')
    d,v=menu_dialog(h,'Local ink adjustment')
    v.addWidget(lab('Drag over an area of the raw drawing. Adjust the ink weight or simplify tiny marks; preview only until Keep revision. Existing finish is still applied afterward.'))
    r=QHBoxLayout();v.addLayout(r)
    base=h.raw.copy().convert('RGB');canvas=CropCanvas(base,lambda *_:update());canvas.editable=True;r.addWidget(canvas,1)
    p=picture(r,'Adjusted raw preview',base)
    weight=QSpinBox();weight.setRange(-2,2);weight.setPrefix('Ink expansion (+) / reduction (−): ');v.addWidget(weight)
    smooth=QComboBox()
    for name,i in [('No texture smoothing',0),('Light smoothing',1),('Strong smoothing',2)]:smooth.addItem(name,i)
    v.addWidget(smooth)
    def update(*_):
        from .crop24 import valid_box
        if not valid_box(canvas.box,base.size):return
        edited=base.copy();edited.paste(core.patch_ink(base,canvas.box,weight.value(),smooth.currentData()),canvas.box);p.set_image(edited)
    def keep():
        from .detail10 import manual_revision
        if not canvas.box:raise ValueError('Select a region first.')
        if not weight.value() and not smooth.currentData():raise ValueError('Choose an ink or texture adjustment first.')
        patch=core.patch_ink(base,canvas.box,weight.value(),smooth.currentData())
        image,dest=manual_revision(Path(h.record['folder']),base,canvas.box,patch)
        h.change_detail(image,dest);d.accept()
    weight.valueChanged.connect(update);smooth.currentIndexChanged.connect(update)
    button(v,'Keep revision (undo available)',lambda:msg(d,'Local ink',keep));button(v,'Cancel',d.reject);show(d)
def critic(h):
    if h.raw is None:raise ValueError('Generate or reopen a take first.')
    d,v=menu_dialog(h,'The Critic · print review')
    image=h.candidate();r=QHBoxLayout();v.addLayout(r)
    ref=Path((h.record or {}).get('folder',''))/'reference.png'
    a=picture(r,'Source reference',ImageOps.contain(h.source,(1000,1000)))
    if ref.is_file():set_art(a,ref)
    picture(r,'Current output',ImageOps.contain(image,(1200,1200)))
    size=QDoubleSpinBox();size.setRange(.5,40);size.setValue(6);size.setSuffix(' in print width');v.addWidget(size)
    result=lab('');v.addWidget(result)
    def refresh(*_):
        m=core.print_metrics(image,size.value())
        result.setText(f"{m['width']} × {m['height']} px | {m['dpi']:.0f} effective DPI | {m['ink']:.1%} black | {m['gray']:.1%} gray pixels\n"
            f"Approx. {m['thin_fraction']:.1%} of ink does not survive a 3-pixel opening ({m['three_pixel_mm']:.2f} mm at this width). Thin-mark estimate only; review your material/tool.")
    refresh();size.valueChanged.connect(refresh)
    warnings=[]
    report=h.record or {}
    if report.get('framing',{}).get('small_face_count'):warnings.append('Small faces in the generation reference.')
    if report.get('mouth_check',{}).get('status')=='review':warnings.append('Mouth opening may differ; review source.')
    if report.get('settings',{}).get('visual_style'):warnings.append('Style example was used. Check for borrowed features.')
    if warnings:v.addWidget(lab(' '.join(warnings)))
    v.addWidget(lab('Artist checklist — manual verification, not an automated likeness score.'))
    for t in ('Correct count, identity and pose','Original eyes, mouth and expression','Original coat, accessories and lettering','No borrowed reference features / background remnants','Minimum marks and gaps suitable for my material'):
        v.addWidget(QCheckBox(t))
    button(v,'Close',d.accept);show(d)
def starting_preset(h):
    d,v=menu_dialog(h,'Starting presets')
    v.addWidget(lab('Explicit starting points for a new take. They do not generate, remove backgrounds or apply another mask. Subject changes reset the framing selector; preview your crop again.'))
    options=QComboBox()
    options.addItem('Animals · illustrated (Banjo guide, 768 px)','animal')
    options.addItem('Animals · source-focused (no guide, 768 px)','animal-source')
    options.addItem('Photo only · original composition (640 px)','photo')
    v.addWidget(options)
    def apply():
        mode=options.currentData();group='Photo only' if mode=='photo' else 'Animals'
        select(h.subject18,group);select(h.guide18,'05-Banjo' if mode=='animal' else '')
        h.ink_mode.setCurrentText('Intelligent ink');h.edge.setCurrentText('640' if mode=='photo' else '768')
        h.denoise.setValue(.82);h.strength.setValue(1);h.cfg.setValue(1.5);h.steps.setValue(20)
        h.status.setText('Starting preset loaded. Guide and sampler selected; check background and framing before Generate.')
        d.accept()
    button(v,'Load starting preset',lambda:msg(d,'Preset',apply));button(v,'Cancel',d.reject);show(d)
def attach(h,prep,style,faces,advanced,menu):
    h.tools27=[]
    def add(layout,title,fn,requires_raw=False):
        b=button(layout,title,lambda:msg(h,title,lambda:fn(h)));h.tools27.append((b,requires_raw));return b
    h.summary27=lab('');prep.insertWidget(0,h.summary27)
    h.review27=QCheckBox('Confirm settings before each generation');prep.insertWidget(1,h.review27)
    b=add(prep,'Reference gallery / import…',gallery);prep.removeWidget(b);prep.insertWidget(5,b)
    b=add(prep,'Help choose subject…',suggest);prep.removeWidget(b);prep.insertWidget(4,b)
    b=add(prep,'Starting presets…',starting_preset);prep.removeWidget(b);prep.insertWidget(5,b)
    ins=add(prep,'Inspect background mask…',inspect_background);prep.removeWidget(ins);prep.insertWidget(prep.count()-1,ins)
    for title,fn in [('Fidelity directions…',fidelity),('Mark important features…',protect)]:
        b=add(style,title,fn);style.removeWidget(b);style.insertWidget(style.count()-1,b)
    for title,fn in [('Local ink adjustment…',local_ink),('The Critic / print review…',critic)]:
        b=add(faces,title,fn,True);faces.removeWidget(b);faces.insertWidget(faces.count()-1,b)
    m=menu.addMenu('Recipes & review')
    for title,fn,raw in [('Starting presets…',starting_preset,False),('Save current settings…',save,False),('Favorite completed take…',lambda h:save(h,True),True),
                         ('Load recipe…',recipe_list,False),('Compare saved takes…',compare,False)]:
        a=m.addAction(title);a.triggered.connect(lambda *_,f=fn,t=title:msg(h,t,lambda:f(h)));h.tools27.append((a,raw))
        b=add(advanced,title,fn,raw);advanced.removeWidget(b);advanced.insertWidget(advanced.count()-1,b)
    for title,fn,raw in [('Review active settings…',lambda h:QMessageBox.information(h,'Active settings',recipe_description(h,h.current_settings24())),False),
                          ('Reference gallery / import…',gallery,False),('Inspect background…',inspect_background,False),
                          ('Mark important features…',protect,False),('The Critic…',critic,True),('Local ink adjustment…',local_ink,True)]:
        a=m.addAction(title);a.triggered.connect(lambda *_,f=fn,t=title:msg(h,t,lambda:f(h)));h.tools27.append((a,raw))
    for name in ('subject18','guide18','crop24','edge','ink_mode','mouth202','seed','strength','denoise','cfg','steps','isolate','frame','lock_faces','auto_detail','threshold','scene_note','binary'):
        w=getattr(h,name)
        for signal in ('currentIndexChanged','valueChanged','toggled','textChanged'):
            if hasattr(w,signal):
                getattr(w,signal).connect(lambda *_:sync(h));break
    sync(h)
def sync(h):
    if not hasattr(h,'summary27'):return
    ready=h.work is None
    for w,raw in h.tools27:w.setEnabled(ready and (not raw or h.raw is not None))
    h.review27.setEnabled(ready)
    if hasattr(h,"portrait29"):
        h.portrait29.setEnabled(ready and h.subject18.currentData()=="Portraits")
        h.portrait29_btn.setEnabled(ready)
    try:h.summary27.setText(recipe_description(h,h.current_settings24()))
    except Exception:h.summary27.setText('Choose subject and framing to review active settings.')
