"""Print-scale cleanup with separate controls for faint lines and crowded ink."""
from PIL import Image,ImageFilter
import numpy as np
from .quality15 import islands

MODES=('Clear ink','Fine detail','Open shadows')
ART=(' Use clean, continuous silhouette edges, tapered internal lines and generous '
     'white openings between adjacent dark shapes. Group small textures into a few '
     'solid shadows. Keep meaningful contours connected and fine features legible '
     'at print size. Preserve the source markings. Use only black ink on white.')
def direction(mode,portrait):
    if mode not in MODES:return ''
    extra=' Preserve eyelid openings, mouth corners, thin eyewear rims and facial hair contours where present.' if portrait else ''
    if mode=='Open shadows':extra+=' Simplify crowded foliage and busy textures. Separate overlapping forms with white channels.'
    if mode=='Fine detail':extra+=' Retain small structural lines without filling narrow gaps.'
    return ART+extra

def finish(image,threshold=128,mode='Clear ink'):
    if mode not in MODES or not 1<=threshold<=254:raise ValueError('Invalid finish or cutoff')
    w,h=image.size
    if w*h*9>20000000:raise ValueError('Use a smaller input for 3x proofing.')
    gray=image.convert('L')
    u=max(.7,min(1.6,max(w,h)/640))
    a=np.asarray(gray,np.float32)
    def blur(im,r):return np.asarray(im.filter(ImageFilter.GaussianBlur(r*u)),np.float32)
    near=blur(gray,.44);mid=blur(gray,2.1);far=blur(gray,9)
    # Require dark ink between two lighter neighbors. This prevents a halo
    # along a single strong edge and avoids promoting uniform midtones.
    r=max(2,round(2*u))
    p=np.pad(near,r,mode='edge')
    def at(x,y):return p[r+y:r+y+h,r+x:r+x+w]
    ridge=np.zeros_like(a)
    for x,y in ((r,0),(0,r),(r,r),(r,-r)):
        across=np.minimum(at(x,y),at(-x,-y))-near
        along=np.maximum(at(-y,x),at(y,-x))-near
        ridge=np.maximum(ridge,across-.38*np.maximum(along,0))
    # Measure transitions per neighborhood, not the size of the black area.
    black=a<128
    changes=(black!=(at(1,0)<128)).astype('float32')+(black!=(at(0,1)<128))
    busy=np.clip((blur(Image.fromarray((changes*127).astype('uint8')),8)-19)/46,0,1)
    fine=mode=='Fine detail';open_ink=mode=='Open shadows'
    strength=1.1 if fine else (.99 if open_ink else .91)
    boost=np.clip(2.3*ridge+1.1*(mid-near)+.7*(far-mid)-8,0,108)
    boost*=strength*(1-.85*busy)*np.clip((a-47)/76,0,1)*np.clip((243-a)/40,0,1)
    # Small white channels between dense marks get a lighter cutoff.
    light=np.clip((a-mid)*.48,0,48)*np.clip((224-a)/44,0,1)
    field=a-boost+light+busy*(36 if open_ink else (4 if fine else 21))
    if open_ink:field+=np.clip((170-far)/85,0,1)*busy*14
    field=np.clip(field,0,255)
    src=Image.fromarray(field.astype('uint8'))
    soft=blur(src,.8 if not open_ink else 1.05)
    mix=.23 if fine else (.28+busy*.28 if open_ink else .38)
    tone=field+(soft-field)*mix
    # Interpolate before making hard cuts. Preserve both ink and white cores.
    tone=np.where(a<=15,np.minimum(tone,threshold*.70),tone)
    tone=np.where(a>=245,np.maximum(tone,threshold+.4*(255-threshold)),tone)
    hi=Image.fromarray(np.clip(tone,0,255).astype('uint8')).resize((3*w,3*h),Image.Resampling.BICUBIC)
    contour=hi.filter(ImageFilter.GaussianBlur((.70 if fine else 1.18)*u))
    ink=np.asarray(contour)<threshold
    cleaned=islands(ink,round((6 if fine else 31 if open_ink else 18)*u*u))
    return Image.fromarray(np.where(cleaned,0,255).astype('uint8')).convert('RGB')
