"""Qt hover help. Bind to labels, value fields and popup choices."""
from PySide6.QtWidgets import QFormLayout,QLabel,QComboBox,QAbstractSpinBox,QPlainTextEdit,QSlider
from PySide6.QtCore import Qt
INK={
 'Portrait fidelity':'Conservative Intelligent ink plus recovery of supported existing faint facial marks. Optional CPU finish; original Intelligent ink generation prompt. No extra GPU pass.',
 'Adaptive ink':'Optional experimental CPU finish. May thin or break fragile marks. Compare with Intelligent ink before approval. Does not change generation instructions.',
 'Intelligent ink':'Region-aware two-tone finish. Protect saved, matching facial geometry; preserve directional highlights and simplify busy shadows. Falls back to gentle portrait cleanup when maps are missing. No additional GPU job.',
 'Clear ink':'Balance thin outlines and white spaces. Works on this take. Also guides the next generation.',
 'Fine detail':'Keep finer glasses, smiles and wing markings. Can retain noise. Also guides the next generation.',
 'Open shadows':'Lighten crowded textures and simplify foliage. Inspect thin lines. Also guides the next generation.',
 'Recover faint lines':'Recover pale rims, folds and outlines before turning the image black and white. May darken face texture.',
 'Clean contours':'Smooth jagged edges, join small breaks and remove compact specks. May simplify fine hair and lettering.',
 'Delicate contours':'Gentler cleanup for whiskers, small letters and jewelry. Keeps more texture.',
 'Polished ink':'The 14.0 finish. Softens rough edges and tiny marks.',
 'Cut ink':'Keep stronger local detail, including small white gaps in shadows.',
 'Sculpted ink':'The 12.0 finish. Emphasize local contrast in shaded artwork.',
 'Engraving':'Bring out faint lines and lighten broad gray shading.',
 'Balanced':'Remove small isolated dots while keeping the overall line weight.',
 'Fine':'Keep tiny marks and slightly lighten the ink.',
 'Bold':'Add weight to pale lines. Small white openings can close.',
 'Original':'Use the earlier basic proof for this mode.'}
TIPS={
 'mouth202':'Portrait lip guidance. Follow photo uses Makeup geometry if available; Closed lips requests a closed mouth; Preserve original opening follows the photograph.',
 'face_detail23':'Adaptive ink or Portrait fidelity. Higher values preserve supported fine eyes, lips and hair marks. Cannot reconstruct missing geometry. No GPU job.',
 'edge':'Pixel target for the longest side. Higher gives the model more room for detail but costs time and GPU memory. Start at 512 for tests.',
 'strength':'How much the trained Icon style influences the drawing. Raise for bolder stylization. Lower if features drift.',
 'denoise':'How freely the model redraws the starting image. Lower preserves more structure and may retain gray. Higher can change expressions.',
 'cfg':'How strongly the model follows the prompt. Higher can exaggerate contrast or distort features. Try 1.5 first.',
 'steps':'Number of drawing passes within one generation. More takes longer and may refine details. Try 16 for a quick test.',
 'seed':'Starting randomness. Reuse the same number to compare settings. Change it for another variation. Smaller numbers are no faster.',
 'notes':'Optional artistic directions for the next generation. Describe what to preserve and what to simplify.',
 'isolate':'Remove the background using your local model. Turn off for a landscape or a prepared cutout.',
 'guidance':'Send style examples alongside your photograph. Turn off to generate without references.',
 'six':'Use all six personal examples together. This can slow generation and increase GPU memory use. Pick a thumbnail for just one.',
 'gallery':'Browse personal style examples. Choosing one can also switch portrait mode or background removal.',
 'style_button':'Choose your own stencil file as a single style example.',
 'reset_style':'Return to the original bundled portrait example.',
 'frame':'Crop and pad around the subject before drawing. Turn off if the hat, hands or other objects get cut off.',
 'portrait':'Use portrait instructions and face-aware preparation for people. Turn off for pets, buildings or scenery.',
 'lock_faces':'Compare detected face shapes after generation on the CPU. Unsafe changes are skipped.',
 'auto_detail':'May run one extra GPU job to redraw a face. Requires Makeup. Leave off for faster tests.',
 'ink_mode':'Choose how the illustration becomes a black and white proof. Works on an existing take without generating again.',
 'binary':'Show and export two colors only. Uncheck to inspect the illustration before ink cleanup.',
 'threshold':'Brightness cutoff for ink. Raise to darken faint marks. Lower to open up shadows. Release to update without a GPU job.',
 'bypass':'Compare against the first generation before local edits. The selected ink finish still applies.',
 'generate_btn':'Start a new ComfyUI job with the current photo and settings.',
 'cancel_btn':'Request cancellation of the active job.',
 'apply_btn':'Use the current preview as your Studio stencil after confirmation.',
 'save_btn':'Save the current preview as a PNG using the displayed finish and cutoff.',
 'folder_btn':'Open the folder with the source, illustration, proof, workflow and report.',
 'resume10':'Load the latest completed take for this exact source photo. No generation needed.',
 'refine10':'Select a region to ink by hand or redraw with an extra GPU pass.',
 'fit14':'Compare facial features against saved landmark maps and preview local changes on the CPU.',
 'archive':'Browse saved changes to this take.',
 'undo10':'Return to the previous preview. Saved revisions stay on disk.',
 'faces':'Choose a detected face or draw a box on the right.',
 'go':'Generate a replacement for the selected area. Uses one GPU pass.',
 'manual':'Draw or erase marks directly without running the model.',
 'stop':'Cancel the current redraw request.',
 'view':'Compare the before image, new drawing, painted result or mask.',
 'erase':'Remove painted changes from the mask or paint white in manual mode.',
 'radius':'Brush radius in pixels. Smaller is better for eyelids and fine cuts.',
 'dx':'Move the new drawing horizontally. Positive moves right.',
 'dy':'Move the new drawing vertically. Positive moves down.',
 'zoom':'Scale the new drawing. 100% is the original size.',
 'undo':'Undo the most recent brush stroke.',
 'clear':'Reset your strokes for this edit.',
 'keep':'Keep the preview as a separate revision. Check the full stencil before applying.',
 'face':'Choose which matched face to adjust. Check the photo alongside the preview.',
 'amount':'Percentage of the proposed adjustment. Lower for a subtle change. Even 100% respects protected areas.'}
def bind(host):
    labels={'radius':'Brush','dx':'X','dy':'Y','zoom':'Size %','amount':'Amount'}
    for key,tip in TIPS.items():
        obj=getattr(host,key,None)
        if not hasattr(obj,'setToolTip'):continue
        targets=[obj]
        for form in host.findChildren(QFormLayout):
            label=form.labelForField(obj)
            if label is not None:targets.append(label)
        if key in labels:targets.extend(l for l in host.findChildren(QLabel) if l.text()==labels[key])
        if key=='threshold':targets.append(host.level)
        if isinstance(obj,QAbstractSpinBox):targets.append(obj.lineEdit())
        if isinstance(obj,QPlainTextEdit):targets.append(obj.viewport())
        if isinstance(obj,QComboBox):
            for i in range(obj.count()):
                name=obj.itemText(i)
                obj.setItemData(i,INK.get(name,tip),Qt.ItemDataRole.ToolTipRole)
        def update(*args,o=obj,k=key,t=tip,items=targets):
            msg=t
            if isinstance(o,QComboBox):
                name=o.currentText()
                msg=name+' — '+INK.get(name,t)+(' No GPU job.' if k=='ink_mode' else '')
            elif isinstance(o,(QAbstractSpinBox,QSlider)):
                value=o.text() if isinstance(o,QAbstractSpinBox) else str(o.value())
                msg=f'{value}  ({o.minimum()} to {o.maximum()})\n'+t
            for target in items:target.setToolTip(msg)
        update()
        if isinstance(obj,QComboBox):obj.currentIndexChanged.connect(update)
        elif isinstance(obj,(QAbstractSpinBox,QSlider)):obj.valueChanged.connect(update)
    for key,check in getattr(host,'checks',{}).items():
        check.setToolTip('Adjust the smile toward the photo.' if key=='lips' else 'Adjust the subject’s '+key.replace('_',' ')+' toward the photo. Sides are from their perspective.')
    if hasattr(host,'threshold'):
        host.threshold.setTracking(False)
        host.threshold.sliderMoved.connect(lambda v:host.level.setText(str(v)))
