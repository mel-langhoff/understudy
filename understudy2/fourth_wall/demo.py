"""Original vector demo. Each drawing uses a common 400 by 600 coordinate grid."""
from math import sin, cos, pi
from random import Random
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PIL import Image
from .model import Pane, Scene


def layer(name, content):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1800" viewBox="0 0 400 600"><g stroke="black" fill="none" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round">{content}</g></svg>'
    im = QImage(1200,1800,QImage.Format.Format_RGBA8888)
    im.fill(0)
    with QPainter(im) as painter:
        QSvgRenderer(svg.encode()).render(painter)
    p = Pane(name)
    p.source = Image.frombytes('RGBA',(1200,1800),bytes(im.constBits()))
    return p


def flower(x,y,r,lean):
    body = f'<path d="M{x} {y} Q{x+lean} {y+80} {x+lean/2} 590" stroke-width="3"/>'
    body += f'<g transform="translate({x} {y}) rotate({lean/3}) scale({r/80})">'
    for j in range(17):
        body += f'<path transform="rotate({j*360/17})" d="M-4 -17 Q-19 -54 -3 -78 L0 -73 L4 -78 Q18 -58 5 -17 M0 -20 L0 -59 M4 -26 L7 -45"/>'
    for j in range(80):
        a,d=2.4*j,2.05*j**.5
        body += f'<circle cx="{cos(a)*d}" cy="{sin(a)*d}" r=".7" fill="black"/>'
    return body+'</g>'


def leaves(x,y,angle):
    parts = f'<g transform="translate({x} {y}) rotate({angle})"><path d="M0 0 Q-12 -80 0 -172"/>'
    for i in range(6):
        for side in (-1,1):
            parts+=f'<path transform="translate(-5 {-i*22-12}) scale({side*(1-i*.09)} {1-i*.09})" d="M0 0 Q7 -34 51 -48 Q25 -4 0 0 L38 -37"/>'
    return parts+'</g>'


def monarch():
    wing = '''<path stroke-width="4" d="M5 0 C16 -43 84 -97 104 -85 Q117 -60 89 -23 Q76 -3 41 2 C77 1 81 26 59 43 Q42 64 17 33 L5 12 Z"/>
    <path stroke-width="2.5" d="M6 1 Q62 -9 65 -41 Q25 -42 6 1 M65 -41 L98 -78 M52 -20 L92 -45 M39 -12 L78 -22 M39 -38 L57 -58 M5 7 Q54 -2 65 18 M7 9 Q37 12 50 40 M11 15 L25 34 M40 4 L59 32"/>
    <path d="M11 -7 Q44 -62 98 -78 Q99 -39 73 -21 L41 -6 M15 21 Q47 62 65 21"/>'''
    wing+=''.join(f'<circle cx="{x}" cy="{y}" r="1.6"/>' for x,y in [(40,-45),(51,-54),(64,-64),(77,-72),(88,-77),(101,-65),(97,-48),(89,-34),(74,-16),(65,-11),(62,36),(55,42),(45,46),(34,42),(26,38)])
    return f'<g transform="translate(192 215) rotate(-18) scale(.86)">{wing}<g transform="scale(-1 1)">{wing}</g><ellipse rx="4" ry="27" fill="black"/><path d="M0 -21 Q0 -43 16 -49 M0 -21 Q-3 -44 -16 -49"/></g>'


def demo():
    rng=Random(29)
    stars=''
    for i in range(46):
        x,y,r=rng.randrange(15,380),rng.randrange(18,295),rng.choice([1,1,2,4])
        if (x-247)**2+(y-95)**2>51**2:
            stars+=f'<path d="M{x-r} {y} h{2*r} M{x} {y-r} v{2*r}"/>'
    moon='<circle cx="247" cy="95" r="39"/><circle cx="247" cy="95" r="44"/>'
    for j in range(16):
        y=60+j*4.5
        d=(39**2-(y-95)**2)**.5
        moon+=f'<path d="M{247-d} {y} h{d*.55}"/>'
    ridge='<path d="M12 318 L68 268 L99 294 L134 271 L199 332 L263 282 L281 298 L334 245 L387 306 M44 290 L68 268 L62 293 L77 282 L90 302 M300 279 L334 245 L317 282 L335 267 L359 287"/>'
    trees=''
    for i in range(15):
        x=18+i*26
        y=rng.randint(318,353)
        trees+=f'<path d="M{x} {y} V390"/>'
        for k in range(1,6):
            trees+=f'<path d="M{x-k*1.5} {y+9*k} L{x} {y+7*k-6} L{x+k*1.5} {y+9*k}"/>'
    return Scene(panes=[layer(*item) for item in [
        ('Monarch',monarch()),('Black-eyed Susan',flower(101,358,74,22)),
        ('Golden bloom',flower(283,395,80,-29)),('Wildflower',flower(203,468,42,9)),
        ('Fern · left',leaves(82,585,-20)),('Fern · right',leaves(297,585,24)),
        ('Tree line',trees),('Front Range',ridge),('Harvest moon',moon),('Starlight',stars)]])
