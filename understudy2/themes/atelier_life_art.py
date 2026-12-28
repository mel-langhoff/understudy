"""Small painted props and illustrated cameos for Alphonse's existing Qt stage."""
import json,math,time
from pathlib import Path
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtGui import QPixmap,QPainter,QPainterPath,QColor,QPen,QLinearGradient,QFont
from .atelier_life import ACTS,TRAVEL
ASSETS=Path(__file__).resolve().parent/"atelier_assets"

def life_pose(key,t,age):
    e=math.sin(math.pi*t)
    if key in ("life_ruffle","life_sneeze","life_offended"):return (6*math.sin(age*18)*e,1+.025*math.sin(age*17)*e)
    if key in ("life_yawn","life_nap","life_messy"):return (5*e,1-.034*e)
    if key in ("life_wake","life_ovation","life_kiss","life_crab","life_conduct","life_export"):return (5*math.sin(age*8)*e,1+.035*math.sin(age*6)*e)
    if key in ACTS:return (2*math.sin(age*2.4)*e,1.)
    return (0.,1.)

def brush(p,fill,stroke=None,sw=1.5):
    p.setBrush(QColor(fill) if fill is not None else Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(stroke),sw) if stroke else Qt.PenStyle.NoPen)
def rect(p,x,y,w,h,col,edge=None,r=0):
    brush(p,col,edge)
    p.drawRoundedRect(QRectF(x,y,w,h),r,r) if r else p.drawRect(QRectF(x,y,w,h))
def ell(p,x,y,w,h,col,edge=None):
    brush(p,col,edge);p.drawEllipse(QRectF(x,y,w,h))
def line(p,x1,y1,x2,y2,col="#F9E6B4",width=2):
    p.setPen(QPen(QColor(col),width,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(x1,y1),QPointF(x2,y2))
def poly(p,points,col,edge=None):
    q=QPainterPath();q.moveTo(*points[0])
    for xy in points[1:]:q.lineTo(*xy)
    q.closeSubpath();brush(p,col,edge);p.drawPath(q)
def glyph(p,x,y,text,size=12,col="#FCE5A5",bold=True):
    f=QFont(p.font());f.setPixelSize(max(1,int(size)));f.setBold(bold)
    p.setFont(f);p.setPen(QColor(col));p.drawText(QPointF(x,y),text)
def star(p,x,y,s,color="#FFF2B0"):
    poly(p,[(x,y-s),(x+s*.22,y-s*.22),(x+s,y),(x+s*.22,y+s*.22),(x,y+s),(x-s*.22,y+s*.22),(x-s,y),(x-s*.22,y-s*.22)],color)
def heart(p,x,y,s,col="#FF569D"):
    q=QPainterPath();q.moveTo(x,y+s*.75)
    q.cubicTo(x-s*1.45,y-s*.24,x-s*.69,y-s*1.05,x,y-s*.38)
    q.cubicTo(x+s*.69,y-s*1.05,x+s*1.45,y-s*.24,x,y+s*.75)
    p.fillPath(q,QColor(col))
def rose(p):
    line(p,1,21,-4,-9,"#52975D",3);ell(p,-12,-1,11,5,"#4B9E69");ell(p,1,5,12,6,"#52975D")
    for i in range(5):ell(p,-4+math.cos(i*1.26)*5,-15+math.sin(i*1.26)*5,10,10,"#D54270","#87284D")
    ell(p,-3,-12,6,6,"#EE7990")
def feather(p,x,y,age,scale=1.):
    p.save();p.translate(x,y);p.rotate(35+25*math.sin(age*2));p.scale(scale,scale)
    q=QPainterPath();q.moveTo(0,12);q.cubicTo(-15,-10,-6,-23,4,-23);q.cubicTo(17,-17,11,3,0,12)
    p.fillPath(q,QColor("#A265AD"));line(p,0,10,4,-17,"#E0ADD7",1.1);p.restore()
def fit(src,box):
    s=min(box.width()/src.width(),box.height()/src.height())
    return QRectF(box.center().x()-src.width()*s/2,box.center().y()-src.height()*s/2,src.width()*s,src.height()*s)
def cover(src,box):
    s=max(box.width()/src.width(),box.height()/src.height())
    return QRectF(src.center().x()-box.width()/s/2,src.center().y()-box.height()/s/2,box.width()/s,box.height()/s)
def images(m):
    if not hasattr(m,"_life_art_cache"):
        cache={}
        for sheet in ("cast","costumes"):
            pix=QPixmap(str(ASSETS/("alphonse_world_"+sheet+".png")));regions={}
            try:
                for k,v in json.loads((ASSETS/("alphonse_world_"+sheet+".json")).read_text("utf8")).items():
                    r=QRectF(*v)
                    if r.isValid() and QRectF(pix.rect()).contains(r):regions[k]=r
            except (OSError,ValueError,TypeError):pass
            cache[sheet]=(pix,regions)
        cache["postcards"]=QPixmap(str(ASSETS/"alphonse_world_postcards.png"))
        m._life_art_cache=cache
    return m._life_art_cache
def pic(p,m,name,box,angle=0,sheet="cast",mirror=False):
    pix,regions=images(m)[sheet];src=regions.get(name)
    if src is None or pix.isNull():return False
    dest=fit(src,box);p.save();p.translate(dest.center());p.rotate(angle);p.scale(-1 if mirror else 1,1)
    p.drawPixmap(QRectF(-dest.width()/2,-dest.height()/2,dest.width(),dest.height()),pix,src);p.restore()
    return True

def prop(p,key,age,t,thumb=None):
    """Hand-size props, painted in a compact 48x48 logical unit."""
    gold="#E9B952";cream="#FFF0D5";pink="#E95198";purple="#4D255E";ink="#321936";green="#69AB73"
    if key in ("life_book","life_study","life_sketch"):
        rect(p,-24,-17,48,35,purple,gold,3)
        for x in (-21,1):
            rect(p,x,-15,20,27,cream,None,2)
            for j in range(4):line(p,x+3,-9+j*5,x+16,-9+j*5,"#B69D80",1.2)
        line(p,0,-15,0,14,gold,1.5)
        if key=="life_sketch":
            line(p,6+math.sin(age*8)*8,-2,22+math.sin(age*8)*8,-18,"#CA8744",4)
            heart(p,-10,4,4,pink)
        elif key=="life_study":star(p,16,-14,5,gold)
    elif key=="life_bonsai":
        poly(p,[(-19,6),(19,6),(13,21),(-13,21)],"#AE4F5D",gold)
        line(p,0,7,-2,-13,"#815235",5);line(p,-1,-4,-14,-14,"#815235",3);line(p,-2,-9,17,-14,"#815235",3)
        for x,y in ((-16,-16),(0,-20),(14,-13),(-3,-11)):ell(p,x-10,y-6,20,13,"#63A960","#356E4A")
        line(p,15,-16,25+math.sin(age*11)*3,-24,gold,2);line(p,15,-16,28,-10,gold,2)
    elif key=="life_espresso":
        ell(p,-23,10,46,9,cream,gold);ell(p,9,-9,14,14,None,gold)
        rect(p,-16,-12,31,24,cream,gold,7);ell(p,-15,-15,29,9,"#64391F",gold)
        for i in range(3):line(p,-7+i*7,-18, -10+i*7+2*math.sin(age*4+i),-27,"#D8C4AD",1.4)
    elif key=="life_paint":
        line(p,-17,-25,-24,27,gold,3);line(p,16,-25,24,27,gold,3);line(p,0,8,0,29,gold,3)
        rect(p,-21,-25,42,37,cream,gold,1);ell(p,-13,-18,20,23,"#A3D5C0");heart(p,-3,-6,10,"#C74F73")
        line(p,9,-8,25+math.sin(age*7)*5,-25,"#C19159",4)
    elif key=="life_conduct":
        line(p,-16,16,17+math.sin(age*9)*9,-23,cream,3);ell(p,-21,12,11,10,gold)
        for i in range(3):glyph(p,-19+i*15,-20+6*math.sin(age*5+i),"♪",12,gold)
    elif key in ("life_cash","life_fan"):
        for i in range(5):
            p.save();p.rotate((-34+i*17) if key=="life_fan" else (i-2)*4)
            xx=-19+i*2;yy=-9-i*3
            rect(p,xx,yy,38,20,"#A9D697","#377653",2);rect(p,xx+3,yy+3,32,14,None,"#4E935C",1)
            glyph(p,xx+15,yy+14,"$",12,"#36764F");p.restore()
    elif key=="life_flip":
        p.save();p.rotate(-12+5*math.sin(age*5))
        rect(p,-13,-25,26,25,pink,gold,4);rect(p,-13,0,26,25,pink,gold,4);rect(p,-10,-22,20,17,"#3D164A",None,2)
        for i in range(3):
            for j in range(3):star(p,-7+i*7,5+j*7,2,cream)
        star(p,14,-24,5+2*math.sin(age*8),cream);p.restore()
    elif key=="life_chain":
        for i in range(7):
            x=-18+i*6;y=4+10*math.sin(i*math.pi/6)
            ell(p,x-4,y-6,8,12,None,gold)
        ell(p,-6,9,12,16,gold,"#9B6724");star(p,3,10,5,cream)
    elif key=="life_mirror":
        ell(p,-20,-26,40,39,gold,"#93601F")
        ell(p,-16,-22,32,31,"#B4DCE5","#FFF2DB")
        line(p,-12,1,5,-17,"#E9FDFF",3);line(p,0,3,12,-10,"#E9FDFF",1.5);rect(p,-4,11,8,20,gold,"#93601F",3)
        star(p,14,-18,5,cream)
    elif key=="life_castle":
        base="#EBC584";dark="#C38D54"
        rect(p,-23,-3,46,24,base,dark,2);rect(p,-10,-20,20,26,base,dark,2)
        for xx in (-23,-15,-7,1,9,17):rect(p,xx,-8,6,7,base,dark,1)
        for xx in (-10,-2,6):rect(p,xx,-25,5,7,base,dark,1)
        rect(p,-5,7,10,14,dark,None,5);line(p,0,-25,0,-38,dark,1.5);poly(p,[(0,-38),(17,-33),(0,-28)],pink)
    elif key=="life_sunscreen":
        p.save();p.rotate(-14+6*math.sin(age*5))
        rect(p,-12,-24,24,39,"#FFF0B0","#B97D41",5);rect(p,-9,15,18,7,pink,gold,3)
        ell(p,-6,-14,12,12,"#FF9D48");glyph(p,-8,9,"SPF",8,"#995329")
        p.restore()
    elif key=="life_shell":
        q=QPainterPath();q.moveTo(0,19);q.cubicTo(-38,0,-26,-26,0,-26);q.cubicTo(26,-26,38,0,0,19)
        brush(p,"#F5D2C3","#B97C6F");p.drawPath(q)
        for i in range(7):
            a=-math.pi*.83+i*math.pi*.66/3;line(p,0,16,23*math.cos(a),23*math.sin(a),"#D79E88",1.6)
        star(p,18,-18,4,cream)
    elif key=="life_cake":
        ell(p,-25,16,50,8,cream,gold);rect(p,-22,-7,44,25,"#E995BC","#A66693",4)
        ell(p,-22,-13,44,13,"#FFF0CE",gold)
        for i in range(3):
            x=-12+i*12;rect(p,x-2,-20,4,11,pink);ell(p,x-2,-26,4,6,"#FFB954")
        for i in range(4):heart(p,-16+i*10,6,3,"#D35586")
    elif key in ("life_loveletter","life_gift"):
        if key=="life_loveletter":
            rect(p,-23,-15,46,30,cream,gold,3);poly(p,[(-23,-14),(0,3),(23,-14)],"#EFD6B8",gold);heart(p,0,4,8,pink)
        else:
            rect(p,-21,-12,42,33,pink,gold,3);rect(p,-23,-18,46,8,"#FA9DCA",gold,2);rect(p,-4,-18,8,39,gold)
            ell(p,-16,-29,16,12,None,gold);ell(p,0,-29,16,12,None,gold)
    elif key in ("life_loupe","life_glasses"):
        ell(p,-23,-23,35,35,"#BDDCE5",gold);ell(p,-20,-20,29,29,"#E8F6F1","#FFF7DA")
        line(p,5,7,20,23,"#A1633D",6);line(p,-16,-5,-2,-17,"#FFFFFF",3)
        star(p,14,-19,5,cream)
    elif key=="life_dremel":
        p.save();p.rotate(-32+3*math.sin(age*10))
        rect(p,-9,-20,18,31,"#526575","#BAC7D6",6);rect(p,-7,-6,14,8,"#303E4B",None,2)
        poly(p,[(-7,11),(7,11),(3,19),(-3,19)],"#B8C8CC");line(p,0,18,0,29,"#D5DCE0",2)
        star(p,0,30,3+2*abs(math.sin(age*13)),"#F8DCA2")
        p.restore()
    elif key=="life_export":
        rect(p,-25,-29,50,58,cream,gold,3)
        paper=QRectF(-21,-25,42,50);p.fillRect(paper,QColor("#FFFFFF"))
        if thumb is not None and not thumb.isNull():
            src=QRectF(thumb.rect());p.drawPixmap(fit(src,paper.adjusted(2,2,-2,-2)),thumb,src)
        else:
            # Generic art card for a manually-triggered act, not a user image.
            p.save();p.translate(0,-2);p.scale(.9,.9);rose(p);p.restore()
    elif key=="life_valentine":
        rose(p)

def full_scene(p,m,key,t,age,stage):
    """Crossfade to a postcard or complete costume portrait inside the rail."""
    a=max(0.,min(1.,t*8,(1-t)*8))
    if a<=0:return False
    if key in TRAVEL:
        pix=images(m)["postcards"]
        if pix.isNull():return False
        i=TRAVEL.index(key);sw=pix.width()//2;sh=pix.height()//2
        src=QRectF((i%2)*sw,(i//2)*sh,sw,sh)
        p.save();p.setOpacity(a)
        rect(p,stage.x(),stage.y(),stage.width(),stage.height(),"#3B243F",None,8)
        frame=stage.adjusted(8,8,-8,-47)
        p.fillRect(frame,QColor("#FFF0D5"))
        photo=frame.adjusted(4,4,-4,-4)
        dest=fit(src,photo)
        p.drawPixmap(dest,pix,src)
        label=ACTS[key][0]
        f=QFont("Georgia");f.setPixelSize(max(10,min(15,int(stage.width()/17))));f.setBold(True)
        p.setFont(f);p.setPen(QColor("#FFF0D5"))
        p.drawText(QRectF(stage.x()+5,stage.bottom()-40,stage.width()-10,26),Qt.AlignmentFlag.AlignCenter,label)
        for j in range(3):star(p,stage.left()+15+j*13,stage.bottom()-12,2.5+1.4*math.sin(age*4+j),"#E8B65B")
        p.restore();return True
    if key in ("life_float","life_halloween","life_christmas","life_graduate"):
        name={"life_float":"float","life_halloween":"vampire","life_christmas":"santa","life_graduate":"graduate"}[key]
        pix,regions=images(m)["costumes"]
        if pix.isNull() or name not in regions:return False
        p.save();p.setOpacity(a)
        bg=QLinearGradient(stage.topLeft(),stage.bottomLeft())
        if key=="life_float":stops=("#B9EDE5","#5FC1CA","#EFE2B5")
        elif key=="life_halloween":stops=("#341D42","#5C2B68","#26182B")
        elif key=="life_christmas":stops=("#284C40","#527F66","#E9D9BF")
        else:stops=("#321A40","#64406B","#2B1C36")
        for v,c in zip((0,.58,1),stops):bg.setColorAt(v,QColor(c))
        q=QPainterPath();q.addRoundedRect(stage,8,8);p.fillPath(q,bg)
        if key=="life_float":
            for i in range(4):
                y=stage.top()+stage.height()*(.5+i*.1)+2.5*math.sin(age*4+i)
                line(p,stage.left()+8,y,stage.right()-8,y,"#D7FFF1",1.2)
        else:
            for i in range(5):
                x=stage.left()+stage.width()*(.12+.19*i);y=stage.top()+stage.height()*(.14+.06*(i%2))
                star(p,x,y,3+2*math.sin(age*4+i),"#F7DBA0")
        bob=3*math.sin(age*5) if key=="life_float" else 1.5*math.sin(age*3)
        box=stage.adjusted(9,7,-9,-9);box.translate(0,bob)
        pic(p,m,name,box,1.8*math.sin(age*3),sheet="costumes")
        # Other UI may read this rectangle for the live mascot preview.
        m._bird_rect=fit(regions[name],box)
        p.restore();return True
    return False

def paint_life(m):
    """Paint only on this widget; never alter the comparison canvases or layout."""
    life=getattr(m,"_life",None)
    if life is None or not m.motion:return
    k=m.choreo.action
    sketching=m.reaction.working and k=="work" and life.flag("artist")
    if m.reaction.working and not sketching:return
    if sketching:k="life_sketch"
    sleeping=life.sleeping and k=="idle"
    if k not in ACTS and not sleeping:return
    w,h=m.width(),m.height()
    if min(w,h)<45:return
    now=time.monotonic();age=max(0.,now-m.choreo.start);t=m.choreo.progress(now)
    if sleeping:k="life_nap";t=.5
    if sketching:t=.5
    fade=max(0.,min(1.,t*8,(1-t)*8));e=math.sin(math.pi*t)
    stage=QRectF(5,5,w-10,h-10)
    p=QPainter(m);p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
    clip=QPainterPath();clip.addRoundedRect(stage,8,8);p.setClipPath(clip)
    if full_scene(p,m,k,t,age,stage):p.end();return
    p.setOpacity(fade)
    b=getattr(m,"_bird_rect",QRectF())
    if b.isEmpty():b=QRectF(w*.2,h*.1,w*.6,h*.8)
    u=max(.65,min(1.18,min(w,h)/235))
    accent="#FFB9E0" if m._trap_outfit else "#FFF2B0"
    anchor=QPointF(min(w-31*u,b.right()-8*u),min(h-31*u,b.top()+b.height()*.69))
    # Movement on the rail is measured in local coordinates; no floating windows.
    if k=="life_dot":
        progress=(t*1.25)%1
        x=14+(w-55)*progress;y=h-29+2*math.sin(age*10)
        pic(p,m,"dot",QRectF(x,y-12,28*u,29*u),6*math.sin(age*9))
        if .35<t<.76:heart(p,x+14,y-15,4,"#F678A6")
    elif k=="life_baby":
        pic(p,m,"baby",QRectF(5,h*.55,w*.31,h*.42),3*math.sin(age*6))
        heart(p,w*.18,h*.57-8*e,6)
    elif k=="life_date":
        x=w*.50+(1-e)*w*.18
        pic(p,m,"lady",QRectF(x,h*.38,w*.46,h*.58),2.5*math.sin(age*3))
        for i in range(4):heart(p,w*(.44+.11*i),h*(.25-.14*((t+i*.16)%1)),4+i*1.2)
    elif k=="life_crab":
        x=9+(w-58)*(.5-.5*math.cos(t*math.pi*3))
        pic(p,m,"crab",QRectF(x,h-51*u,49*u,43*u),8*math.sin(age*12),mirror=math.sin(t*math.pi*3)<0)
        for i in range(3):ell(p,x-i*7,h-10-i*2,3,2,"#BD925F")
    elif k=="life_passport":
        pic(p,m,"luggage",QRectF(w*.58,h*.6,w*.38,h*.37),-5*math.sin(age*5))
        star(p,w*.83,h*.63,4+2*math.sin(age*5),accent)
    elif k=="life_graduate":
        pic(p,m,"degree",QRectF(w*.61,h*.52,w*.35,h*.42),3*math.sin(age*4))
    elif k in ("life_yawn","life_nap"):
        for i in range(3):
            glyph(p,w*.76+i*5,h*.24-i*10+3*math.sin(age*2+i),"z" if i<2 else "Z",10+i*3,accent)
    elif k in ("life_sneeze","life_ruffle","life_messy"):
        for i in range(4):
            x=b.center().x()+math.cos(i*1.6)*(b.width()*.45+19*e)
            y=b.top()+b.height()*.22+math.sin(i*2.1)*17+21*e
            if k=="life_sneeze":
                ell(p,x,y,5+6*e,5+6*e,"#F8F2E5")
            else:feather(p,x,y,age+i,.5+.18*e)
        if k=="life_messy":
            p.save();p.translate(anchor);p.scale(u*.75,u*.75);prop(p,"life_espresso",age,t);p.restore()
    elif k=="life_offended":
        # Exclamation marks and an expressive scribble, rather than disturbing the chat.
        for i in range(2):glyph(p,b.right()-15+i*6,b.top()+20-i*5,"!",17,"#FF7DA6")
        q=QPainterPath();q.moveTo(b.left()+7,b.top()+11)
        for i in range(7):q.lineTo(b.left()+7+i*3,b.top()+11+(-1 if i%2 else 1)*5)
        p.setPen(QPen(QColor("#F7A0D6"),2));p.drawPath(q)
    elif k in ("life_kiss","life_valentine"):
        for i in range(5):
            y=h*(.53-.43*((t+i*.12)%1))
            heart(p,w*(.25+i*.12)+3*math.sin(age*3+i),y,4+i*.8)
        if k=="life_valentine":
            p.save();p.translate(anchor);p.scale(u,u);prop(p,k,age,t);p.restore()
    elif k in ("life_wake","life_ovation","life_newyear"):
        for i in range(7):
            x=w*(.1+.13*i);y=h*(.19+.28*((i*.17+t)%1))
            star(p,x,y,3+3*abs(math.sin(age*7+i)),accent)
    elif k=="life_halloween":
        # Older/missing costume asset fallback: no silent empty act.
        p.save();p.translate(anchor);ell(p,-20,-12,40,26,"#E68B40","#9D502E")
        for xx in (-8,0,8):line(p,xx,-10,xx,11,"#B66938",1.3)
        line(p,0,-12,2,-18,"#759757",3);p.restore()
    elif k in ("life_christmas","life_float"):
        p.save();p.translate(anchor);p.scale(u,u)
        if k=="life_christmas":prop(p,"life_gift",age,t)
        else:ell(p,-24,-10,48,24,"#F28BBE","#BF538E");ell(p,-14,-5,28,12,"#BFE8DE")
        p.restore()
    else:
        dy=-6*e+1.5*math.sin(age*5)
        if k=="life_export":anchor=QPointF(min(w-33*u,b.right()-2*u),min(h-40*u,b.top()+b.height()*.68))
        p.save();p.translate(anchor.x(),anchor.y()+dy);p.rotate(3*math.sin(age*4)*e);p.scale(u,u)
        prop(p,k,age,t,getattr(m,"_life_thumb",None));p.restore()
        if k in ("life_export","life_glasses","life_chain"):star(p,anchor.x()+16*u,anchor.y()-24*u,4+2*math.sin(age*6),accent)
    p.end()
