"""Source-first portrait conditioning; no new model, network or donor pixels."""
import numpy as np

DIRECTION = (
    "Create a finished hand-drawn two-tone engraving stencil from image one, not a grayscale photograph. "
    "Preserve each person's exact observed head angle, facial outline, age, gaze, expression, nose, mouth and proportions. "
    "Preserve the original composition and every visible accessory, including hands and objects. "
    "Follow the actual light and dark values: light hair, beard and moustache remain light with selective dark strand groups; "
    "dark hair retains true highlights. Use short contours for subtle facial planes, retaining defining creases and asymmetry "
    "without exaggerating them. Do not invent eyes or other features hidden by an object. "
    "Use deliberate tapered ink shapes, connected contours, open white highlights and restrained solid shadows. "
    "Light fabric stays predominantly white with sparse, source-supported folds, not striped or zebra-like decorative shadows. "
    "Keep the actual edges and openings of hats, glasses, masks and transparent objects. "
    "No invented text, texture, extra wrinkles or beautification. Preserve every visible face, including small faces in groups. "
    "Pure black ink and white paper, no grayscale, gradients, hatching or photo texture."
)
def direction(settings):
    extra = (" Image two is an example of stroke weight only. Never borrow its subject, shadow shapes, objects or composition."
             if settings.visual_style else "")
    return DIRECTION + extra + (" " + settings.prompt_text.strip() if settings.prompt_text.strip() else "")

def diagnostics(raw,ref):
    # A warning only: tonal statistics cannot certify likeness or illustration quality.
    a=np.asarray(raw.convert("L"),dtype=float);p=np.asarray(ref.convert("L"),dtype=float)
    fg=p<225
    if not fg.any():fg=np.ones_like(a,dtype=bool)
    v=a[fg];mid=float(np.mean((v>35)&(v<220)))
    black=float(np.mean(v<=35));white=float(np.mean(v>=220))
    return {"foreground_midtones":round(mid,4),"foreground_black":round(black,4),"foreground_white":round(white,4),
            "warning":"Raw illustration is predominantly midtone; inspect for photo-like failure before approving." if mid>.60 else "",
            "likeness_verified":False}

def attach(host,layout):
    from PySide6.QtWidgets import QPushButton,QCheckBox
    host.portrait29=QCheckBox("Portrait 29 · source-first generation")
    host.portrait29.setToolTip("Improved source face search and reference sizing; uses the original Icon prompt. Uncheck for exact 27 generation settings.")
    host.portrait29.setChecked(False)
    host.portrait29_btn=QPushButton("Load Portrait 29 quality preset")
    def preset():
        host.subject18.setCurrentIndex(host.subject18.findData("Portraits"))
        host.guide18.setCurrentIndex(host.guide18.findData(""))
        host.portrait29.setChecked(True)
        host.edge.setCurrentText("768");host.denoise.setValue(.88)
        host.steps.setValue(24);host.cfg.setValue(1.5);host.strength.setValue(1)
        host.ink_mode.setCurrentText("Intelligent ink")
        host.auto_detail.setChecked(False);host.lock_faces.setChecked(True)
        host.crop24.setCurrentIndex(host.crop24.findData("full"))
        host.status.setText("Portrait 29.1 loaded · original Icon prompt. Review framing and style guide, then Generate.")
    host.portrait29_btn.clicked.connect(preset)
    host.preset19.clicked.connect(lambda:host.portrait29.setChecked(False))
    layout.addWidget(host.portrait29_btn);layout.addWidget(host.portrait29)
    def sync(*_):
        from .ui27 import sync as sync27
        host.portrait29.setEnabled(host.work is None and host.subject18.currentData()=="Portraits")
        host.portrait29_btn.setEnabled(host.work is None)
        host.crop_cache24=None
        sync27(host)
    host.subject18.currentIndexChanged.connect(sync)
    host.portrait29.toggled.connect(sync)
    sync()
