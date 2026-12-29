"""Preserve the actual lip opening. Local landmarks only; no identity or emotion classifier."""
import json
from pathlib import Path
import numpy as np

MODES=('auto','closed','preserve')

def mouth(points):
    """Measure inner lip gap perpendicular to the mouth axis, robust to head tilt."""
    try:p=np.asarray(points,dtype=float)
    except (TypeError,ValueError):return {'state':'unknown','gap_ratio':None}
    if p.shape!=(478,2) or not np.isfinite(p).all():return {'state':'unknown','gap_ratio':None}
    axis=p[308]-p[78];width=float(np.linalg.norm(axis))
    if width<=1e-7:return {'state':'unknown','gap_ratio':None}
    vertical=np.array([-axis[1],axis[0]])/width
    gaps=np.array([abs(float((p[b]-p[a])@vertical))/width for a,b in ((82,87),(13,14),(312,317))])
    median=float(np.median(gaps));center=float(gaps[1])
    # Conservative: near-closed gaps remain closed; uncertain small openings
    # use "preserve" instructions. Geometry alone cannot show tooth visibility.
    if max(gaps)<.045:state='closed'
    elif center>=.12 and median>=.07:state='open'
    else:state='parted_or_uncertain'
    return {'state':state,'gap_ratio':round(center,5)}

def conflict(source,candidate):
    a=source['state'];b=candidate['state']
    return (a=='closed' and b=='open') or (a=='open' and b=='closed')

def entries(folder,framing,source_size):
    """Read source-only, existing Makeup face exports; project into prepared frame."""
    path=Path(folder)/'portrait-map'/'face_map.json'
    try:
        meta=json.loads(path.read_text('utf8'));w,h=meta['image_size_wh']
        if [w,h]!=list(source_size):raise ValueError('Source landmark dimensions differ.')
        x=y=pad=0;W,H=w,h
        if framing.get('status')=='applied':
            if framing['source_size']!=[w,h]:raise ValueError('Portrait crop dimensions differ.')
            x,y,_,_=framing['crop_box'];pad=framing['padding'];W,H=framing['framed_size']
        result=[]
        for face in meta['faces']:
            rows=face['landmarks']
            if [v['index'] for v in rows]!=list(range(478)):continue
            p=np.asarray([[v['x']*w,v['y']*h] for v in rows],dtype=float)
            if not np.isfinite(p).all():continue
            mid=(p[78]+p[308])/2
            px,py=(mid-[x-pad,y-pad])/[W,H]
            if not 0<=px<=1 or not 0<=py<=1:continue
            result.append(dict(**mouth(p),x=round(float(px),3),y=round(float(py),3)))
        return result
    except (OSError,KeyError,TypeError,IndexError,ValueError,ZeroDivisionError):return []

def guidance(folder,settings,framing,source_size):
    mode=settings.mouth_mode
    if not settings.portrait:return {'mode':mode,'status':'disabled','faces':[]}
    faces=entries(folder,framing,source_size) if mode=='auto' else []
    return {'mode':mode,'status':('manual' if mode!='auto' else 'mapped' if faces else 'photo_only'),'faces':faces}

def direction(mode,info=None):
    base=(' Preserve every original mouth contour, lip contact or opening and expression exactly. '
          'Never turn closed lips into an opening or change a neutral expression into a grin. '
          'Depict teeth only if actually visible in the source. A closed mouth uses the natural lip seam and no teeth. ')
    if mode=='closed':
        return (' Requested mouth treatment: keep the lips together on all depicted people, with a natural lip seam and no visible teeth or mouth cavity. Preserve the original lip proportions, mouth corners, and surrounding facial anatomy. ')
    if mode=='preserve':return base+'Follow the original lip opening for each subject, including any slight gap; do not widen or narrow it.'
    rows=(info or {}).get('faces',[])
    if not rows:return base
    # State the observed geometry and position. Unmapped, occluded or uncertain
    # faces retain the general source-only instruction; avoid guessing teeth.
    def label(row):
        x,y=row['x'],row['y']
        horiz='left' if x<.38 else 'right' if x>.62 else 'center'
        vert='upper' if y<.35 else 'lower' if y>.65 else 'middle'
        return f'face in the {vert} {horiz} (mouth near {round(x*100)}% across, {round(y*100)}% down)'
    parts=[]
    for row in sorted(rows,key=lambda p:(p['x'],p['y'])):
        state=row['state']
        if state=='closed':parts.append(f'{label(row)} has closed lips; keep the lip seam closed with no teeth or mouth cavity.')
        elif state=='open':parts.append(f'{label(row)} has an open mouth; retain the original opening shape without inventing teeth or a larger smile.')
        elif state=='parted_or_uncertain':parts.append(f'For the {label(row)}, follow the reference lip spacing carefully, retaining any subtle gap.')
    return base+' '.join(parts)

def check_initial(folder,raw,face_report,mode='auto'):
    """Compare only unambiguous maps already made by Likeness Lock; no new pass."""
    from .. import likeness as lk
    stage=Path(folder)/'face-check'/'likeness'/'before'
    data=face_report.get('before_proposals',{})
    try:
        match=lk.partial_pairs(data)
        if not match:return {'status':'unavailable','reason':'No mapped photo and drawing face pairs.'}
        a,sa,ha=lk.load_points(stage/'source',Path(folder)/'face-check'/'source.png')
        b,sb,hb=lk.load_points(stage/'base',raw)
        if ha!=hb:raise ValueError('Landmark models differ.')
        rows=[]
        for i,j in match.items():
            original=mouth(a[i]*np.asarray(sa));generated=mouth(b[j]*np.asarray(sb))
            expected={'state':'closed'} if mode=='closed' else original
            rows.append({'source_index':i,'drawing_index':j,'source':original,'drawing':generated,
                         'possible_mismatch':bool(conflict(expected,generated))})
        total=sum(row['possible_mismatch'] for row in rows)
        return {'status':'review' if total else 'mapped','possible_mismatches':total,'faces':rows,
                'note':'Initial drawing only; geometry heuristic, not verified likeness or final proof.'}
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
        return {'status':'unavailable','reason':str(exc)}
