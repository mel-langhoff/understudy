"""Region-aware, conservative CPU ink renderer. No semantic model or pixel warping."""
from pathlib import Path
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

MODE='Intelligent ink'
DESCRIPTION=('Region-aware two-tone proof. Protect mapped eyes, lips and eyewear; '
             'retain directional highlights around hair and simplify busy shadow shapes. '
             'Uses existing Makeup maps if they match the illustration, otherwise a gentle contour-aware fallback. No extra GPU job.')

def direction(settings):
    subject=settings.subject18 or ('Portraits' if settings.portrait else 'Photo only')
    common=(' Make deliberate black shapes with continuous boundaries and readable white openings. '
            'Retain defining contours and real markings. Simplify noise into coherent shapes without inventing details.')
    specific={
        'Portraits':(' Preserve actual face shape, eyelid openings, gaze, eyebrows, lip opening, age, facial hair, and any eyewear. '
                     'Keep the nose and cheeks readable with selective shadows rather than broad photographic gray. '
                     'Sculpt the existing hair direction into connected black masses and sweeping white cuts. '
                     'Keep the actual clothing outline, seams and distinguishing patterns; simplify incidental folds.'),
        'Animals':(' Keep the species, anatomy, gaze, muzzle and exact markings. Separate important whiskers and eyes. '
                   'Group fur into directional locks, not repetitive tiny marks.'),
        'Landscape':(' Follow the original skyline, terrain and viewpoint. Group distant foliage and rock texture into '
                     'broad readable masses and preserve meaningful near silhouettes and sky openings.'),
        'Architecture':(' Preserve exact roof edges, perspective, openings and major structural seams. Keep important straight lines. '
                        'Simplify brick and incidental surface texture without removing defining architectural details.'),
        'Botanicals':(' Separate overlapping petals, leaf edges and branching stems. Keep large petal and leaf shapes readable. '
                      'Retain defining veins and flower centers; simplify incidental dense foliage.'),
        'Insects':(' Preserve the actual wing markings, veins, antennae and anatomy. Maintain sharp connected veins and open '
                   'gaps between dark cells, without inventing a symmetrical pattern.'),
    }
    return common+specific.get(subject,'')

def _a(im):
    return np.asarray(im,dtype=np.float32)

def _unit(im):
    return Image.fromarray(np.rint(np.clip(im,0,1)*255).astype(np.uint8))

def _blur(a,r):
    return _a(Image.fromarray(np.rint(np.clip(a,0,255)).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)))

def _mapped(image,record):
    """Only verified map pixels and positional source pairs; never map by filename alone."""
    if not record or not record.get('folder'):
        return [],'no saved drawing map',False
    from .. import likeness as lk
    base=Path(record['folder'])/'face-check'/'likeness'
    for stage in ('after','before'):
        folder=base/stage
        try:
            meta=json.loads((folder/'proposals.json').read_text('utf8'))
            pairs=lk.partial_pairs(meta)
            if not pairs:continue
            saved=folder/'base'/'source.png'
            with Image.open(saved) as im:
                if im.size!=image.size or ImageChops.difference(im.convert('RGB'),image.convert('RGB')).getbbox():
                    continue
            points,size,_=lk.load_points(folder/'base',saved)
            if size!=image.size or len(points)!=meta['base_count']:
                continue
            result=[]
            for j in pairs.values():
                pts=points[j]*np.array(size)
                p=pts[lk.OVAL];lo=p.min(0);hi=p.max(0)
                if not np.isfinite(pts).all() or min(hi-lo)<14 or max(hi-lo)>1.4*max(size):
                    continue
                if np.any(lo<-.25*np.array(size)) or np.any(hi>1.25*np.array(size)):
                    continue
                result.append(pts)
            if result:
                complete=len(result)==meta['source_count']==meta['base_count']
                return result,stage+' · '+('complete' if complete else 'partial')+' positional map',complete
        except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError):
            continue
    return [],'no exact drawing map',False

def fields(size,points):
    """Soft spatial priors, not hair or clothing segmentation. Facial protection takes precedence."""
    from ..likeness import OVAL,FEATURES
    def canvas():return Image.new('L',size)
    face,feature,head,body=canvas(),canvas(),canvas(),canvas()
    fp,kp,hp,bp=[ImageDraw.Draw(m) for m in (face,feature,head,body)]
    for p in points:
        oval=p[OVAL];lo=oval.min(0);hi=oval.max(0);w,h=hi-lo
        if min(w,h)<14:continue
        cx,cy=(lo+hi)/2
        path=list(map(tuple,oval))
        fp.polygon(path,fill=255)
        fp.line(path+[path[0]],fill=255,width=max(3,round(w*.13)),joint='curve')
        # Cover the eye area across both eyes and bridge, including possible glasses.
        eyes=p[FEATURES['right_eye']+FEATURES['left_eye']+FEATURES['right_brow']+FEATURES['left_brow']]
        el=eyes.min(0)-[w*.24,h*.14];er=eyes.max(0)+[w*.24,h*.14]
        kp.rounded_rectangle((*el,*er),radius=max(2,round(w*.09)),fill=255)
        for name in ('lips','nose'):
            xy=p[FEATURES[name]]
            a=xy.min(0)-[w*.10,h*.08];b=xy.max(0)+[w*.10,h*.08]
            kp.ellipse((*a,*b),fill=255)
        # Priors only around the head and below the chin. Never classify an
        # individual pixel as hair or clothes; strong contours override these.
        hp.ellipse((cx-.95*w,lo[1]-.62*h,cx+.95*w,hi[1]+.30*h),fill=255)
        bp.ellipse((cx-1.55*w,hi[1]-.18*h,cx+1.55*w,hi[1]+2.60*h),fill=255)
    def soft(im,r):return _a(im.filter(ImageFilter.GaussianBlur(r)))/255
    u=max(.6,max(size)/768)
    f=soft(face,2.0*u);k=soft(feature,1.2*u)
    protection=np.maximum(f,k)
    return protection,k,soft(head,7*u)*(1-protection),soft(body,10*u)*(1-protection)

def _ridges(a,r):
    """Dark and light line evidence across opposing neighbors; not single-edge halos."""
    h,w=a.shape
    p=np.pad(a,r,mode='edge')
    def at(x,y):return p[r+y:r+y+h,r+x:r+x+w]
    dark=np.zeros_like(a);light=np.zeros_like(a)
    for x,y in ((r,0),(0,r),(r,r),(r,-r)):
        a1,b1=at(x,y),at(-x,-y)
        c,d=at(-y,x),at(y,-x)
        dark=np.maximum(dark,np.minimum(a1,b1)-a-.35*np.maximum(np.maximum(c,d)-a,0))
        light=np.maximum(light,a-np.maximum(a1,b1)-.35*np.maximum(a-np.minimum(c,d),0))
    return dark,light

def finish(image,threshold=128,portrait=False,record=None,info=None):
    """Create a 3x binary proof (bounded to 20M px) from the active illustration.
    No new features, point movements, photo compositing, or inference jobs.
    """
    if not 1<=threshold<=254:raise ValueError('Invalid ink threshold')
    w,h=image.size
    if min(w,h)<2:raise ValueError('Image too small for ink processing')
    if w*h>2200000:raise ValueError('Image too large for ink processing')
    scale=max(1,min(3,int((20000000/(w*h))**.5)))
    subject=(record or {}).get('settings',{}).get('subject18') or ('Portraits' if portrait else 'Photo only')
    is_portrait=portrait or subject=='Portraits'
    points,status,complete=_mapped(image,record) if is_portrait else ([], 'not a portrait',False)
    # If a face is missing or a revision has no corresponding map, protect the
    # whole portrait conservatively, instead of guessing its feature positions.
    if points:
        face,features,head,body=fields((w,h),points)
    else:
        face=features=head=body=np.zeros((h,w),np.float32)
    delicate=subject in ('Insects','Architecture','Animals')
    dense=subject in ('Landscape','Botanicals')
    gentle=is_portrait and not complete
    a=_a(image.convert('L'))
    u=max(.65,min(2.,max(w,h)/768))
    near=_blur(a,.48*u)
    mid=_blur(a,1.6*u)
    broad=_blur(a,7*u)
    dark,light=_ridges(near,max(1,round(2*u)))
    small_dark,small_light=_ridges(a,max(1,round(u)))
    # Thin facial and engraving details can be a single pixel in a small
    # AI image. Use their strongest plausible cross-line evidence.
    fine_weight=np.maximum(features,.65 if delicate else .3)
    dark=np.maximum(dark,small_dark*fine_weight)
    light=np.maximum(light,small_light*fine_weight)
    d=np.clip(dark/42,0,1);l=np.clip(light/42,0,1)
    thin=np.clip(np.maximum(dark,light)/48,0,1)
    # Local coherence separates directional marks from mottled texture. A
    # highly oriented seam, vein or hair ribbon keeps its fine detail.
    dy,dx=np.gradient(near)
    jxx=_blur(np.clip(dx*dx/8,0,255),2.2*u)
    jyy=_blur(np.clip(dy*dy/8,0,255),2.2*u)
    jxy=_blur(np.clip(dx*dy/8+128,0,255),2.2*u)-128
    coherence=np.clip(np.sqrt((jxx-jyy)**2+4*jxy*jxy)/(jxx+jyy+12),0,1)
    busy=np.clip(_blur(np.abs(near-mid)*4,4*u)/100,0,1)
    # Tone-dependent ambiguity: solid black and white are retained; only
    # intermediate shades and boundaries can be simplified.
    amb=np.clip(np.minimum(a-12,243-a)/44,0,1)
    main_simplify=.17 if delicate or gentle else .32 if dense else .24
    grouping=main_simplify+.20*body+.12*head
    grouping*= (1-.88*face)*(1-.84*thin)*(1-.66*coherence)
    smooth=a+(mid-a)*grouping
    shadow=np.clip((broad-65)/88,0,1)*np.clip((a-55)/83,0,1)
    lift=(10.+14.*busy*(1-coherence)+16.*face+8.*body)*shadow
    if delicate or gentle:lift*=.48
    lift*=1-.82*features*thin
    # Recover genuine dark ridges and white channels using the original
    # illustration, stronger near eye/mouth features and head highlights.
    ridge_strength=(18 if dense else 25)+38*features+10*head
    ribbon=(13 if delicate else 20)+23*head+13*features
    tone=smooth+amb*(lift-ridge_strength*d*(1-.50*busy*(1-coherence))+ribbon*l)
    # In sensitive regions keep the original values for nearly-solid ink,
    # and make changes to intermediate shades especially small.
    keep=.48*features*(1-.82*thin)
    tone=tone*(1-keep)+a*keep
    tone=np.where(a<=12,np.minimum(tone,max(0,threshold-9)),tone)
    tone=np.where(a>=243,np.maximum(tone,min(255,threshold+9)),tone)
    # Compact noise cleanup: isolated pixels only. Preserve real narrow
    # lines, facial features, and the patterned marks in delicate subjects.
    if not delicate and not gentle:
        mask=tone<threshold
        p=np.pad(mask,1,mode='edge')
        neighbors=sum(p[1+y:1+y+h,1+x:1+x+w].astype(np.uint8)
                      for x in (-1,0,1) for y in (-1,0,1) if x or y)
        outside=(face<.06)&(features<.06)&(head<.25)&(coherence<.45)
        remove=mask&(neighbors==0)&outside&(a>38)&(a<210)
        tone=np.where(remove,np.minimum(255,threshold+20),tone)
    # Bicubic subpixel contour refinement. Strong thin lines and small
    # highlights stay sharp, while smoothing is biased toward broad masses.
    src=Image.fromarray(np.rint(np.clip(tone,0,255)).astype(np.uint8))
    if scale>1:
        hi=src.resize((scale*w,scale*h),Image.Resampling.BICUBIC)
        softened=hi.filter(ImageFilter.GaussianBlur(.83*u))
        smoothing=np.clip((.34+.18*body+.08*dense)*(1-.93*face)*(1-.85*thin)*(1-.62*coherence),0,.58)
        if gentle or delicate:smoothing*=.6
        hi=Image.composite(softened,hi,_unit(smoothing).resize(hi.size,Image.Resampling.BILINEAR))
    else:hi=src
    proof=hi.point(lambda v:0 if v<threshold else 255).convert('RGB')
    if info is not None:
        info.update(mode=MODE,subject=subject,map_status=status,mapped_faces=len(points),
                    complete_face_map=complete,source='active illustration only',scale=scale,
                    protected_fraction=round(float((face>.5).mean()),5),
                    black_fraction=round(proof.convert('L').histogram()[0]/(proof.width*proof.height),5),
                    note='Head and body regions are soft geometric priors, not semantic segmentation.')
    return proof
