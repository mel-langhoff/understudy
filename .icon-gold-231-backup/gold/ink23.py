"""Adaptive regional print threshold. Uses the existing illustration, not a second generation."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from .ink22 import _mapped, fields, _a, _blur, _ridges, _unit, direction as previous_direction

MODE='Adaptive ink'
DEFAULT_DETAIL=70
DESCRIPTION=('Adaptive local black/white cutoffs for broad shadows and narrow features. '
             'Facial detail preservation adjusts skin-shadow relief and the visibility of existing eyes, lips, eyebrows and eyewear. CPU only.')

def direction(settings):
    extra=(' Keep illumination changes as deliberate ink shapes rather than photographic midtones. '
           'Use decisive dark contours and open white gaps. Do not fill recognizable fine features with broad shadow shapes.')
    if settings.portrait:
        extra+=(' Keep the eye and nose separation especially clear where faces touch or overlap. '
                'Retain each actual lip opening and visible tooth shape. Prefer readable white channels over black shadow blobs.')
    return previous_direction(settings)+extra

def _clip(x):return np.clip(x,0,1)

def _skin(size,points):
    """Inside the verified oval only, feathered inwards. Keep the silhouette and contact edge."""
    from ..likeness import OVAL
    skin=Image.new('L',size);pen=ImageDraw.Draw(skin)
    for pts in points:
        poly=pts[OVAL]
        # A tight inner polygon keeps exterior outlines and occlusion edges.
        center=poly.mean(0);poly=center+(poly-center)*.95
        pen.polygon(list(map(tuple,poly)),fill=255)
    return _a(skin.filter(ImageFilter.GaussianBlur(max(.6,max(size)/768*1.3))))/255

def finish(image,threshold=128,portrait=False,record=None,face_detail=DEFAULT_DETAIL,info=None):
    if not 1<=threshold<=254:raise ValueError('Invalid ink threshold')
    if not 0<=face_detail<=100:raise ValueError('Facial detail preservation must be 0–100')
    w,h=image.size
    if min(w,h)<2 or w*h>2200000:raise ValueError('Image dimensions outside safe CPU proof range')
    scale=max(1,min(3,int((20000000/(w*h))**.5)))
    subject=(record or {}).get('settings',{}).get('subject18') or ('Portraits' if portrait else 'Photo only')
    is_portrait=portrait or subject=='Portraits'
    amount=face_detail/100 if is_portrait else 0.
    delicate=subject in ('Insects','Architecture','Animals')
    dense=subject in ('Landscape','Botanicals')
    pts,status,complete=_mapped(image,record) if is_portrait else ([], 'not a portrait',False)
    if pts:
        face,features,head,body=fields((w,h),pts)
        skin=_skin((w,h),pts)
    else:
        face=features=head=body=skin=np.zeros((h,w),np.float32)
    a=_a(image.convert('L'))
    u=max(.55,min(2,max(w,h)/768))
    near=_blur(a,.48*u)
    mid=_blur(a,2.0*u)
    local=_blur(a,5.5*u)
    # Contrast envelope distinguishes flat gray shading from strongly defined
    # ink shapes. Use a small morphological span, not an image-wide contrast.
    span=max(3,min(11,2*round(3*u)+1))
    gray=image.convert('L')
    bright=_blur(_a(gray.filter(ImageFilter.MaxFilter(span))),2.1*u)
    dark_bg=_blur(_a(gray.filter(ImageFilter.MinFilter(span))),2.1*u)
    contrast=bright-dark_bg
    shadows=_clip((a-9)/32)*_clip((222-a)/65)
    # Multi-scale ridge evidence from opposing neighbors. A narrow dark mark
    # surrounded by lighter ink is different from an isolated step edge.
    d0,l0=_ridges(a,1)
    d1,l1=_ridges(near,max(1,round(2*u)))
    d2,l2=_ridges(near,max(2,round(4*u)))
    d=np.maximum.reduce([d0*.90,d1,d2*.82])
    l=np.maximum.reduce([l0*.90,l1,l2*.82])
    ink_ridge=_clip((d-5)/33)
    white_ridge=_clip((l-5)/28)
    structure=np.maximum(ink_ridge,white_ridge)
    contrast_gate=_clip((contrast-8)/53)
    # Broad local shadows get their own lower cutoff. The original fixed
    # threshold is still the user's global ink-weight control. For a shaded
    # cheek with local tone 95 the local cutoff can fall near 50–70 rather
    # than making the entire cheek solid black. The offset scales with the
    # user's threshold and fades near supported structural contours.
    shade_cut=np.minimum(float(threshold),np.maximum(24,local-13-10*amount+(threshold-128)*.68))
    shade_strength=(.22 if delicate else .46 if dense else .36)
    uncovered=(1-skin)*(1-face)
    if is_portrait:
        # No exact face map? Use a restrained content-based fallback over
        # the full illustration; never claim to know where the faces are.
        shade_strength+=amount*(.72 if not complete else .10)*uncovered
    strength=np.clip(shade_strength+skin*(.22+.57*amount),0,.97)
    strength*= (1-.70*ink_ridge)*(1-(.12 if is_portrait else .32)*contrast_gate)
    # Hair/cloth hints are soft and optional; a dark mass should not be
    # bleached by the facial relief meant for a cheek.
    strength*= (1-.40*head)*(1-.25*body)
    cutoff=threshold+(shade_cut-threshold)*strength*shadows
    # Preserve faint, genuine narrow dark ink. Recover existing light cuts
    # inside dark areas independently of dark-ridge recovery.
    feature_gain=(19 if delicate else 15)+(16+34*amount)*features+12*amount*skin
    if is_portrait and not complete:feature_gain+=amount*21*uncovered
    # Gate by contrast and darkness relative to local bright envelope, so
    # flat midtones or pixel noise cannot be promoted to new outlines.
    local_ink=_clip((bright-a-4)/36)
    cutoff+=feature_gain*ink_ridge*contrast_gate*local_ink*shadows
    light_gain=(26 if delicate else 32)+25*head+10*amount*features
    if is_portrait and not complete:light_gain+=12*amount*uncovered
    cutoff-=light_gain*white_ridge*contrast_gate*shadows*_clip((a-dark_bg-4)/32)
    # Relative-contrast rescue: once a fine dark mark is supported on
    # both sides, use the local light level as its cutoff ceiling. This is
    # particularly important for faint teeth separations and eyelid lines.
    face_context=np.maximum(features,.52*skin)
    if is_portrait and not complete:
        face_context=np.maximum(face_context,.77*uncovered)
    dark_support=_clip((d-6)/23)*_clip((bright-a-7)/30)*_clip((bright-136)/70)
    rescue_cut=np.minimum(217.,bright-16+(threshold-128)*.64)
    rescue_weight=np.clip((.24+amount*.88*face_context)*dark_support*shadows,0,.95)
    cutoff+=np.maximum(0,rescue_cut-cutoff)*rescue_weight
    # Symmetric white-cut rescue. Restrict it to an existing light ridge
    # surrounded by dark ink, rather than creating a new white hair stroke.
    light_support=_clip((l-8)/24)*_clip((a-dark_bg-8)/32)*_clip((104-dark_bg)/65)
    white_cut=np.maximum(28.,dark_bg+17+(threshold-128)*.55)
    white_weight=(.38+.22*head+.20*amount*uncovered)*light_support*shadows
    cutoff-=np.maximum(0,cutoff-white_cut)*np.clip(white_weight,0,.85)
    # Subtle smoothing of broad contour edges only; preserve fine lines, all
    # near-solid black/white cores, and highly protected facial features.
    grouping=(.15 if delicate else .23 if dense else .19)+.15*body+.10*head
    grouping*= (1-.90*structure)*(1-.86*face)
    tone=a+(mid-a)*grouping
    score=tone-cutoff
    # In a complete map, very soft midtone shadow within the mapped face may
    # be opened a bit more; true black cores and local dark ridges remain.
    quiet=(1-contrast_gate*.65)*(1-ink_ridge)*(1-white_ridge)
    score+=skin*amount*11*quiet*shadows
    # Exact source cores: keep unequivocal near-black and paper rather than
    # manufacturing white holes or texture. Slider cannot change geometry.
    score=np.where(a<=10,np.minimum(score,-24),score)
    score=np.where(a>=245,np.maximum(score,24),score)
    tone8=Image.fromarray(np.rint(np.clip(128+score,0,255)).astype(np.uint8))
    if scale>1:
        hi=tone8.resize((w*scale,h*scale),Image.Resampling.BICUBIC)
        soft=hi.filter(ImageFilter.GaussianBlur(.82*u))
        blend=np.clip((.24+.14*body+.10*dense)*(1-.94*structure)*(1-.90*face),0,.48)
        hi=Image.composite(soft,hi,_unit(blend).resize(hi.size,Image.Resampling.BILINEAR))
    else:hi=tone8
    proof=hi.point(lambda v:0 if v<128 else 255).convert('RGB')
    if info is not None:
        def region_mean(region):
            return round(float(cutoff[region>.5].mean()),1) if np.any(region>.5) else None
        info.update(mode=MODE,subject=subject,face_detail=int(face_detail),map_status=status,mapped_faces=len(pts),
                    complete_face_map=complete,scale=scale,
                    cutoff_mean=round(float(cutoff.mean()),1),
                    skin_cutoff=region_mean(skin),feature_cutoff=region_mean(features),
                    head_cutoff=region_mean(head),body_cutoff=region_mean(body),
                    black_fraction=round(proof.convert('L').histogram()[0]/(proof.width*proof.height),5),
                    note='Soft spatial priors; content-only fallback when no exact drawing map matches. No new facial features.')
    return proof
