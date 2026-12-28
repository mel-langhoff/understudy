"""Physical units in inches. Alpha masks store the engraved area in white."""
from dataclasses import dataclass, field, asdict
from pathlib import Path
import json, math, os, tempfile, zipfile
from io import BytesIO
import numpy as np
from PIL import Image, ImageOps


@dataclass
class Pane:
    name: str
    visible: bool = True
    x: float = 0
    y: float = 0
    scale: float = 1
    angle: float = 0
    mirror: bool = False
    threshold: int = 160
    invert: bool = False
    # Keep source out of dataclass serialization. Projects embed PNGs.
    source = None

    def mask(self):
        if self.source is None:
            return None
        rgba = np.asarray(self.source)
        gray = np.asarray(self.source.convert('L'))
        ink = (gray < self.threshold) ^ self.invert
        return Image.fromarray(np.where(ink, rgba[:,:,3], 0).astype('uint8'))

    def render(self, width, height, dpi):
        w,h = round(width*dpi),round(height*dpi)
        mask = self.mask()
        if mask is None:
            return Image.new('L',(w,h))
        if self.mirror:
            mask = ImageOps.mirror(mask)
        # Inverse mapping keeps memory bounded even for large zooms.
        ratio = self.scale * min(w/mask.width,h/mask.height)
        rad = math.radians(self.angle)
        c,s = math.cos(rad)/ratio,math.sin(rad)/ratio
        x,y = w/2+self.x*dpi,h/2+self.y*dpi
        return mask.transform((w,h),Image.Transform.AFFINE,
            (c,s,mask.width/2-c*x-s*y,-s,c,mask.height/2+s*x-c*y),
            Image.Resampling.BILINEAR)


def artwork(path):
    with Image.open(path) as im:
        if im.width*im.height > 48000000:
            raise ValueError("Image exceeds 48 megapixels")
        im = ImageOps.exif_transpose(im).convert('RGBA')
        im.thumbnail((3000,3000),Image.Resampling.LANCZOS)
        return im


@dataclass
class Scene:
    width: float = 4
    height: float = 6
    thickness: float = .125
    gap: float = .125
    led: str = '#72ebff'
    brightness: int = 82
    material: str = 'Acrylic'
    wood: str = 'Walnut'
    backdrop: str = 'Midnight'
    panes: list = field(default_factory=lambda:[Pane(f'Pane {i+1:02}') for i in range(10)])

    @property
    def depth(self):
        return len(self.panes)*self.thickness+(len(self.panes)-1)*self.gap

    def save(self,path):
        path = Path(path)
        meta = asdict(self)
        meta['version'] = 1
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
            name = tmp.name
        try:
            with zipfile.ZipFile(name,'w') as z:
                z.writestr('project.json',json.dumps(meta))
                for i,p in enumerate(self.panes):
                    if p.source is not None:
                        with z.open(f'{i}.png','w') as fp:
                            p.source.save(fp,format='PNG')
            os.replace(name,path)
        finally:
            Path(name).unlink(missing_ok=True)

    @classmethod
    def load(cls,path):
        import re
        def check(value):
            if not value:
                raise ValueError("Unsupported or damaged Fourth Wall project")
        def number(v,a,b):
            check(type(v) in (int,float) and a<=v<=b)
        with zipfile.ZipFile(path) as z:
            check(z.getinfo('project.json').file_size<1000000)
            meta = json.loads(z.read('project.json'))
            check(meta.pop("version")==1)
            rows = meta.pop('panes')
            check(1<=len(rows)<=24)
            scene = cls(**meta,panes=[])
            for value in (scene.width,scene.height):
                number(value,1,16)
            number(scene.thickness,.01,.5)
            number(scene.gap,0,2)
            number(scene.brightness,0,100)
            check(type(scene.brightness) is int and re.fullmatch('#[0-9a-fA-F]{6}',scene.led))
            check(scene.material in MATERIAL and scene.wood in WOOD and scene.backdrop in BACK)
            for i,row in enumerate(rows):
                pane = Pane(**row)
                check(isinstance(pane.name,str) and len(pane.name)<=512)
                check(all(type(v) is bool for v in (pane.visible,pane.mirror,pane.invert)))
                number(pane.scale,.05,4)
                number(pane.angle,-180,180)
                number(pane.threshold,1,255)
                for v in (pane.x,pane.y):
                    number(v,-32,32)
                fn=f'{i}.png'
                if fn in z.namelist():
                    check(z.getinfo(fn).file_size<40000000)
                    with Image.open(BytesIO(z.read(fn))) as embedded:
                        check(embedded.width*embedded.height<=48000000)
                        pane.source=embedded.convert('RGBA')
                scene.panes.append(pane)
            return scene


MATERIAL = {'Acrylic':'#80d9ff','Glass':'#4bfab1','Frosted':'#e6e9fc'}
WOOD = {'Walnut':'#794732','Maple':'#cf9861','Ebony':'#382e32'}
BACK = {'Midnight':'#172936','Plum':'#39203a','Slate':'#405058','Black':'#07080b'}
