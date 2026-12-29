"""Non-destructive editing session. Applying it rasterizes a composed ink mask."""
from dataclasses import dataclass
from copy import copy
from PIL import Image, ImageChops, ImageDraw
from .model import Pane

@dataclass
class EditState:
    ink: Image.Image
    overlays: list[Pane]


def as_art(mask):
    result = Image.new("RGBA", mask.size, (0,0,0,0))
    result.putalpha(mask)
    return result


class Draft:
    def __init__(self, scene, index):
        self.width, self.height = scene.width, scene.height
        self.dpi = min(300, 3000/max(self.width,self.height))
        self.ink = scene.panes[index].render(self.width,self.height,self.dpi)
        self.overlays = []
        self.past = []
        self.future = []

    def snapshot(self):
        return EditState(self.ink.copy(), [copy(p) for p in self.overlays])

    def remember(self):
        self.past.append(self.snapshot())
        self.past = self.past[-20:]
        self.future.clear()

    def history(self, src, dst):
        if src:
            dst.append(self.snapshot())
            state = src.pop()
            self.ink, self.overlays = state.ink, state.overlays

    def overlay(self, image, name):
        self.remember()
        p = Pane(name)
        p.source = image
        self.overlays.append(p)
        return p

    def composed(self):
        result = self.ink
        for p in self.overlays:
            result = ImageChops.lighter(result, p.render(self.width,self.height,self.dpi))
        return result

    def merge(self):
        self.remember()
        self.ink = self.composed().copy()
        self.overlays.clear()

    def stroke(self, start, end, diameter, erase=False):
        # All coordinates in pixels of the editing mask.
        if self.overlays:
            raise ValueError("Merge overlays before drawing")
        draw = ImageDraw.Draw(self.ink)
        fill = 0 if erase else 255
        n=max(1,round(diameter*self.dpi))
        draw.line([start,end],fill=fill,width=n)
        for x,y in (start,end):
            r=(n-1)/2
            draw.ellipse((x-r,y-r,x+r,y+r),fill=fill)

    def result(self, original):
        p = Pane(original.name, visible=original.visible)
        p.source = as_art(self.composed())
        return p
