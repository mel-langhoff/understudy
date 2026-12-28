from pathlib import Path
from PIL import ImageOps
from PySide6.QtCore import QMarginsF,QSizeF,QRectF
from PySide6.QtGui import QPdfWriter,QPainter,QPageSize,QImage,QPageLayout


def stencil(scene,pane):
    ink=pane.render(scene.width,scene.height,300)
    return ImageOps.invert(ink).point(lambda v: 255 if v>=128 else 0, mode='1')


def export(scene,directory):
    folder=Path(directory)
    active=[(i,p) for i,p in enumerate(scene.panes,1) if p.visible]
    if not active:
        raise ValueError("Show at least one pane first.")
    folder.mkdir(parents=True,exist_ok=False)
    pdf=QPdfWriter(str(folder/'templates.pdf'))
    pdf.setResolution(300)
    size=QPageSize(QSizeF(scene.width,scene.height),QPageSize.Unit.Inch,'Pane',QPageSize.SizeMatchPolicy.ExactMatch)
    pdf.setPageLayout(QPageLayout(size,QPageLayout.Orientation.Portrait,QMarginsF(),QPageLayout.Unit.Inch))
    pdf.setTitle("The Fourth Wall | Print at actual size")
    index=[]
    painter=QPainter()
    if not painter.begin(pdf):
        raise OSError("Cannot write PDF")
    painter.setRenderHint(QPainter.RenderHint.LosslessImageRendering)
    try:
        for page,(i,p) in enumerate(active):
            if page and not pdf.newPage():
                raise OSError("Cannot add PDF page")
            im=stencil(scene,p)
            im.save(folder/f'pane-{i:02}.png',dpi=(300,300))
            img=QImage(im.convert('L').tobytes(),im.width,im.height,im.width,QImage.Format.Format_Grayscale8).copy()
            painter.drawImage(QRectF(0,0,pdf.width(),pdf.height()),img)
            blank=' [blank]' if im.getextrema()==(255,255) else ''
            index.append(f'Page {page+1} | Pane {i:02} | {p.name}{blank}')
    finally:
        painter.end()
    (folder/'order.txt').write_text(f'{scene.width} x {scene.height} inches. Print at Actual size, 100%.\nFront to back\n'+'\n'.join(index),encoding='utf8')
    return folder
