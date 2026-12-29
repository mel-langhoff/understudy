"""One CPU renderer for the live proof and the finish gallery."""
from PIL import Image, ImageOps

MODES=("Intelligent ink","Portrait fidelity","Adaptive ink","Clear ink","Fine detail","Open shadows","Clean contours",
       "Recover faint lines","Delicate contours","Polished ink","Cut ink",
       "Sculpted ink","Engraving","Balanced","Fine","Bold","Original")

def render(image, threshold, mode, portrait=False, record=None, face_detail=70):
    if mode=="Portrait fidelity":
        from .ink26 import finish
        return finish(image,threshold,portrait,record,face_detail)
    if mode=="Adaptive ink":
        from .ink23 import finish
        return finish(image,threshold,portrait,record,face_detail)
    if mode=="Intelligent ink":
        from .ink22 import finish
        return finish(image,threshold,portrait,record)
    if mode in ("Clear ink","Fine detail","Open shadows"):
        from .quality17 import finish
        return finish(image,threshold,mode)
    if mode=="Recover faint lines":
        from .recovery16 import finish
        return finish(image,threshold)
    if mode in ("Clean contours","Delicate contours"):
        from .quality15 import finish
        return finish(image,threshold,mode=="Delicate contours")
    if mode=="Polished ink":
        from .quality14 import finish
        return finish(image,threshold)
    if mode=="Cut ink":
        from .quality13 import finish
        return finish(image,threshold)
    if mode=="Sculpted ink":
        from .quality12 import finish
        return finish(image,threshold)
    if mode=="Engraving":
        from .quality11 import finish
        return finish(image,threshold)
    if mode in ("Balanced","Fine","Bold"):
        from .ink_finish import render as ink
        return ink(image,threshold,mode)
    if mode=="Original":
        if portrait:
            from .portrait import finish
            return finish(image,threshold)
        from .engine import proof
        return proof(image,threshold)
    raise ValueError("Unknown ink finish: "+str(mode))

def rendered(image,threshold,mode,portrait=False,record=None,include_layers=True,face_detail=70):
    proof=render(image,threshold,mode,portrait,record,face_detail)
    if include_layers and record and record.get('face19_layers'):
        from .face19 import print_layers
        proof=print_layers(proof,image,record,threshold)
    return proof

def preview(im,size):
    # Full proof is rendered at normal resolution; preview is downsampled last.
    pic=ImageOps.contain(im.convert('RGB'),size,Image.Resampling.LANCZOS)
    canvas=Image.new('RGB',size,'white')
    canvas.paste(pic,((size[0]-pic.width)//2,(size[1]-pic.height)//2))
    return canvas

def gallery(image,threshold,modes,portrait,record,include_layers,emit,cancel,face_detail=70):
    done=0
    for name in modes:
        if cancel():break
        try:
            proof=rendered(image,threshold,name,portrait,record,include_layers,face_detail)
            if cancel():break
            thumb=preview(proof,(168,132))
            large=preview(proof,(640,640))
            emit(name,thumb,large,None)
            del proof
        except Exception as exc:
            if cancel():break
            emit(name,None,None,str(exc))
        done+=1
    return done
