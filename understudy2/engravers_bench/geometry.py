"""Aspect-preserving physical print geometry, matching Studio's 300 dpi fit."""
from dataclasses import dataclass
from PIL import Image, ImageOps, ImageDraw
import math

MM_PER_INCH=25.4
DPI=300

@dataclass(frozen=True)
class PrintFit:
    source_size: tuple
    width_in: float
    height_in: float
    margin_in: float = 0.15
    dpi: int = DPI

    def __post_init__(self):
        w,h=self.source_size
        if any(type(n) is not int or n<=0 for n in (w,h)):
            raise ValueError("Invalid artwork dimensions.")
        if any(not math.isfinite(v) for v in (self.width_in,self.height_in,self.margin_in)):
            raise ValueError("Print dimensions must be finite.")
        if self.margin_in < 0 or min(self.width_in,self.height_in)<=2*self.margin_in:
            raise ValueError("Page dimensions must exceed both margins.")
        if type(self.dpi) is not int or self.dpi<=0:
            raise ValueError("Invalid output resolution.")
        if min(self.available_px)<1:
            raise ValueError("Artwork area is smaller than one print pixel.")

    @property
    def page_px(self):
        return round(self.width_in*self.dpi),round(self.height_in*self.dpi)

    @property
    def available_px(self):
        return (round((self.width_in-2*self.margin_in)*self.dpi),
                round((self.height_in-2*self.margin_in)*self.dpi))

    @property
    def artwork_px(self):
        # Same integer fit convention as PIL ImageOps.contain in Studio.
        w,h=self.source_size; x,y=self.available_px
        if w/h > x/y:
            return x,max(1,round(x*h/w))
        return max(1,round(y*w/h)),y

    @property
    def artwork_mm(self):
        return tuple(n*MM_PER_INCH/self.dpi for n in self.artwork_px)

    @property
    def sampling_mm(self):
        # Axis order (y, x) for NumPy arrays.
        w,h=self.source_size; a,b=self.artwork_mm
        return b/h,a/w

    def px_area(self, area_mm2):
        y,x=self.sampling_mm
        return area_mm2/(y*x)

def parse_size(s):
    w,h=str(s).lower().replace("×","x").split("x")
    return float(w.strip()),float(h.strip())

def print_page(image,fit,mirror=False):
    if image.size!=fit.source_size:
        raise ValueError("Print fit refers to another artwork.")
    if mirror:image=ImageOps.mirror(image)
    # Keep binary proof binary (nearest sampling); existing Studio uses Lanczos.
    fitted=image.convert("RGB").resize(fit.artwork_px,Image.Resampling.NEAREST)
    page=Image.new("RGB",fit.page_px,"white")
    page.paste(fitted,((page.width-fitted.width)//2,(page.height-fitted.height)//2))
    return page

def calibration_page(dpi=DPI):
    """US Letter check sheet. Verify 25.4 mm/50 mm horizontal and vertical marks."""
    page=Image.new("RGB",(round(8.5*dpi),round(11*dpi)),"white")
    d=ImageDraw.Draw(page)
    font_size=max(12,round(dpi*.08))
    from PIL import ImageFont
    try:font=ImageFont.truetype("arial.ttf",font_size)
    except OSError:
        try:font=ImageFont.load_default(size=font_size)
        except TypeError:font=ImageFont.load_default()
    d.text((dpi//2,dpi//2),"Understudy | physical print calibration",font=font,fill="black")
    d.text((dpi//2,dpi//2+font_size*2),"Print at Actual size / 100%. Measure between the center of end ticks.",font=font,fill="black")
    x,y=round(dpi*.8),round(dpi*1.8)
    def line(x,y,length,label,vertical=False):
        width=max(1,round(dpi*.008)); tick=round(dpi*.09)
        if vertical:
            d.line((x,y,x,y+length),fill="black",width=width)
            for t in (y,y+length):d.line((x-tick,t,x+tick,t),fill="black",width=width)
            d.text((x+2*tick,y+length//2),label,font=font,fill="black")
        else:
            d.line((x,y,x+length,y),fill="black",width=width)
            for t in (x,x+length):d.line((t,y-tick,t,y+tick),fill="black",width=width)
            d.text((x,y+tick*2),label,font=font,fill="black")
    line(x,y,dpi,"25.4 mm / 1 inch")
    line(x,y+dpi,round(50*dpi/MM_PER_INCH),"50 mm")
    line(x,y+2*dpi,dpi,"25.4 mm / 1 inch",True)
    line(x+2*dpi,y+2*dpi,round(50*dpi/MM_PER_INCH),"50 mm",True)
    return page
