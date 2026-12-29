"""Offline diagnostic measurements, not a semantic likeness or aesthetic model."""
from PIL import Image, ImageOps
import numpy as np
from scipy import ndimage as ndi

SIZE=512
def rgb(path):
    with Image.open(path) as im:
        im=ImageOps.exif_transpose(im).convert('RGBA')
        return Image.alpha_composite(Image.new('RGBA',im.size,'white'),im).convert('RGB')

def canvas(im):
    return np.asarray(ImageOps.pad(im,(SIZE,SIZE),method=Image.Resampling.LANCZOS,color='white').convert('L'))

def boundary(mask):
    return mask & ~ndi.binary_erosion(mask,structure=np.ones((3,3)),border_value=0)

def edge_f1(a,b,tolerance=3):
    if not a.any() or not b.any(): return None
    precision=(ndi.distance_transform_edt(~b)[a]<=tolerance).mean()
    recall=(ndi.distance_transform_edt(~a)[b]<=tolerance).mean()
    return float(2*precision*recall/(precision+recall)) if precision+recall else 0.

def assess(prediction, source=None, reference=None, print_width=4., min_feature_mm=.35):
    if print_width<=0 or min_feature_mm<=0: raise ValueError('Physical settings must be positive')
    im=rgb(prediction); raw=np.asarray(im)
    strict=np.all(raw==0,axis=2)|np.all(raw==255,axis=2)
    near=np.all(raw<=20,axis=2)|np.all(raw>=235,axis=2)
    g=canvas(im); ink=g<128; n=int(ink.sum()); coverage=n/ink.size
    labels,num=ndi.label(ink,structure=np.ones((3,3)))
    areas=np.bincount(labels.ravel())[1:]
    mm_per_pixel=print_width*25.4/SIZE
    tiny_area=max(1,round((min_feature_mm/mm_per_pixel)**2))
    thin_radius=min_feature_mm/mm_per_pixel/2
    dist=ndi.distance_transform_edt(ink)
    # Fraction of ink in distance-transform ridge locations whose local diameter is small.
    ridge=ink & (dist==ndi.maximum_filter(dist,size=3))
    ridge_count=int(ridge.sum())
    outline=boundary(ink)
    ys,xs=np.where(ink)
    occupied=float((ys.max()-ys.min()+1)*(xs.max()-xs.min()+1)/ink.size) if n else 0.
    gray=np.asarray(im.convert('L'))
    native_ink=float((gray<128).mean())
    warnings=[]
    if native_ink<.005 or native_ink>.995: warnings.append('Blank or nearly solid output')
    if strict.mean()<.98: warnings.append('Not strictly black and white')
    if n and areas[areas<=tiny_area].sum()/n>.02: warnings.append('Many small disconnected marks; inspect deliberately dotted styles')
    result={'width':im.width,'height':im.height,'strict_bw':float(strict.mean()),'near_bw':float(near.mean()),
            'native_ink':native_ink,'analysis_ink':coverage,'components':int(num),
            'tiny_components':int((areas<=tiny_area).sum()),'tiny_ink_fraction':float(areas[areas<=tiny_area].sum()/n) if n else None,
            'thin_ridge_fraction':float((ridge & (dist<thin_radius)).sum()/ridge_count) if ridge_count else None,
            'contour_density':float(outline.mean()),'bounding_box_fraction':occupied,
            'reference_ink_iou':None,'reference_boundary_f1':None,'source_edge_proximity':None,
            'warnings':warnings}
    def compatible(other): return abs((im.width/im.height)/(other.width/other.height)-1)<=.05
    if reference:
        ref=rgb(reference)
        if compatible(ref):
            ref_ink=canvas(ref)<128
            union=(ink|ref_ink).sum()
            result['reference_ink_iou']=float((ink&ref_ink).sum()/union) if union else None
            result['reference_boundary_f1']=edge_f1(outline,boundary(ref_ink))
        else: warnings.append('Reference aspect ratio differs; spatial reference metrics withheld')
    if source:
        src=rgb(source)
        if compatible(src):
            a=canvas(src).astype(float); a=ndi.gaussian_filter(a,1.2)
            mag=np.hypot(ndi.sobel(a,0),ndi.sobel(a,1))
            edges=mag>max(20,np.percentile(mag,90))
            if edges.any() and outline.any():
                result['source_edge_proximity']=float((ndi.distance_transform_edt(~edges)[outline]<=4).mean())
        else: warnings.append('Source aspect ratio differs; source proximity withheld')
    return result
