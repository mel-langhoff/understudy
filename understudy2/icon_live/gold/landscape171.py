"""Landscape override keeps previous settings intact when switched off."""
from dataclasses import replace
from PySide6.QtWidgets import QCheckBox,QLineEdit,QWidget,QVBoxLayout

def settings_for(host,base):
    overrides=dict(landscape=True,portrait=False,portrait_guide='',visual_style=False,
        remove_background=False,auto_frame=False,auto_detail=False,
        prompt_text=host.scene_note.text().strip())
    if hasattr(base,'all_six'):overrides['all_six']=False
    return replace(base,**overrides)

def sync(host,busy):
    on=host.landscape.isChecked()
    host.landscape.setEnabled(not busy)
    host.scene_note.setVisible(on)
    host.scene_note.setEnabled(not busy)
    for key in ('portrait','gallery','reset_style','style_button','six','guidance','frame',
                'isolate','auto_detail','lock_faces','notes'):
        item=getattr(host,key,None)
        if item is None:continue
        if on:
            item.setEnabled(False)
        elif not busy and key in host.scene_enabled:
            item.setEnabled(host.scene_enabled[key])
    if not on:host.scene_enabled.clear()

def attach(host,layout):
    panel=QWidget();row=QVBoxLayout(panel);row.setContentsMargins(0,0,0,0)
    host.landscape=QCheckBox('Landscape · full photo only (overrides portrait and all guides)')
    host.landscape.setToolTip('Keeps the whole scene. Ignores disabled options and saved directions. Turn off to restore them.')
    host.scene_note=QLineEdit()
    host.scene_note.setPlaceholderText('Optional landscape directions, e.g. keep the cliff edge and simplify the trees')
    host.scene_note.setToolTip('Only these optional notes are added to the landscape prompt.')
    host.scene_enabled={}
    row.addWidget(host.landscape);row.addWidget(host.scene_note);layout.insertWidget(0,panel)
    def change(active):
        if active:
            for key in ('portrait','gallery','reset_style','style_button','six','guidance','frame',
                        'isolate','auto_detail','lock_faces','notes'):
                item=getattr(host,key,None)
                if item is not None:host.scene_enabled[key]=item.isEnabled()
        sync(host,False)
        host.status.setText('Landscape · full frame, zero style examples. Disabled controls are ignored.' if active else 'Previous settings restored.')
    host.landscape.toggled.connect(change)
    sync(host,False)
