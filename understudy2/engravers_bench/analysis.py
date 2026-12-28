"""Round-probe raster estimates. No AI, CUDA, or mandatory SciPy dependency."""
from dataclasses import dataclass
import math
import numpy as np
from PIL import Image, ImageOps

def binary_ink(image, threshold=128):
    if not 1<=threshold<=255:
        raise ValueError("Threshold must be 1–255.")
    rgba=image.convert("RGBA")
    rgb=Image.alpha_composite(Image.new("RGBA",rgba.size,"white"),rgba).convert("L")
    return np.asarray(rgb)<threshold

def image_of(ink):
    return Image.fromarray(np.where(ink,0,255).astype(np.uint8),"L").convert("RGB")

def _axis_distance(f, spacing):
    """Exact 1D squared parabolic-envelope transform for a batch of columns."""
    h,w=f.shape
    col=np.arange(w); k=np.zeros(w,dtype=np.int32)
    v=np.empty((h,w),np.int32); z=np.empty((h+1,w),np.float64)
    v[0]=0;z[0]=-np.inf;z[1]=np.inf
    a=spacing*spacing
    def cross(q):
        p=v[k,col].astype(np.float64)
        return ((f[q]-f[p.astype(np.int32),col])+a*(q*q-p*p))/(2*a*(q-p))
    for q in range(1,h):
        s=cross(q)
        remove=s<=z[k,col]
        while np.any(remove):
            k[remove]-=1
            s=cross(q)
            remove=s<=z[k,col]
        k+=1;v[k,col]=q;z[k,col]=s;z[k+1,col]=np.inf
    k.fill(0)
    out=np.empty_like(f,dtype=np.float64)
    for q in range(h):
        advance=z[k+1,col]<q
        while np.any(advance):
            k[advance]+=1
            advance=z[k+1,col]<q
        p=v[k,col]
        out[q]=f[p,col]+a*(q-p.astype(np.float64))**2
    return out

def distance_numpy(seeds, sampling=(1.0,1.0)):
    """Exact anisotropic Euclidean distances to seed PIXEL CENTERS, pure NumPy.

    Horizontal nearest-seed search, followed by a vectorized vertical squared
    distance transform in cache-friendly column blocks.
    """
    seeds=np.asarray(seeds,dtype=bool)
    if seeds.ndim!=2 or min(seeds.shape)<1:
        raise ValueError("Expected a nonempty 2D mask.")
    sy,sx=map(float,sampling)
    if min(sy,sx)<=0 or not all(map(math.isfinite,(sy,sx))):
        raise ValueError("Invalid physical pixel size.")
    h,w=seeds.shape
    if not seeds.any():
        return np.full((h,w),np.inf,dtype=np.float64)
    # Finite sentinel larger than every possible real squared distance.
    huge=4*((h*sy)**2+(w*sx)**2+1)
    f=np.empty((h,w),dtype=np.float64); x=np.arange(w,dtype=np.int32)[None,:]
    for a in range(0,h,128):
        b=min(h,a+128);s=seeds[a:b]
        left=np.maximum.accumulate(np.where(s,x,-2*w),axis=1)
        right=np.minimum.accumulate(np.where(s,x,3*w)[:,::-1],axis=1)[:,::-1]
        d=np.minimum(x-left,right-x).astype(np.float64)*sx
        f[a:b]=np.where(s.any(axis=1)[:,None],d*d,huge)
    out=np.empty_like(f)
    for a in range(0,w,256):
        b=min(w,a+256)
        out[:,a:b]=_axis_distance(f[:,a:b],sy)
    return np.sqrt(out,out=out)

def distance_to(seeds,sampling=(1.,1.),use_scipy=True):
    seeds=np.asarray(seeds,dtype=bool)
    if seeds.ndim!=2 or min(seeds.shape)<1:raise ValueError("Expected a nonempty 2D mask.")
    if not seeds.any():return np.full(seeds.shape,np.inf,dtype=np.float64)
    if use_scipy:
        try:from scipy.ndimage import distance_transform_edt
        except (ImportError,OSError):pass
        else:return distance_transform_edt(~seeds,sampling=sampling)
    return distance_numpy(seeds,sampling)

def inside_distance(ink,sampling):
    # The area beyond the stencil is unmarked/white.
    padded=np.pad(ink,1,constant_values=False)
    return distance_to(~padded,sampling)[1:-1,1:-1]

def round_reach(region,distance,radius,sampling):
    """Opening by a round probe represented on the physical pixel lattice."""
    centers=region & (distance>radius)
    if not centers.any():return np.zeros_like(region)
    reachable=distance_to(centers,sampling)<=radius
    return reachable & region

@dataclass
class Result:
    ink: np.ndarray
    narrow_ink: np.ndarray
    narrow_gap: np.ndarray
    contours: np.ndarray
    fills: np.ndarray
    effective_mm: float
    sampling_mm: tuple
    artwork_mm: tuple
    basis: str
    engraved_white: bool
    def report(self):
        ink_count=int(self.ink.sum());gap_count=int((~self.ink).sum())
        narrow=int(self.narrow_ink.sum());gaps=int(self.narrow_gap.sum())
        return {
            "method":"Discrete circular probe opening at physical source pixel scale; white gap probe centers limited to artwork canvas.",
            "width_mm":self.effective_mm,"width_basis":self.basis,
            "artwork_mm":list(self.artwork_mm),"mm_per_source_pixel_yx":list(self.sampling_mm),
            "probe_diameters_in_source_pixels_yx":[self.effective_mm/q for q in self.sampling_mm],
            "resolution_warning":self.effective_mm<2*max(self.sampling_mm),
            "engrave_white":self.engraved_white,
            "ink_pixels":ink_count,"unreached_ink_pixels":narrow,
            "unreached_ink_percent":round(100*narrow/max(1,ink_count),2),
            "unreached_white_pixels":gaps,
            "unreached_white_percent_of_white":round(100*gaps/max(1,gap_count),2),
            "ink_coverage_percent":round(100*ink_count/self.ink.size,2),
            "contour_pixels":int(self.contours.sum()),"fill_pixels":int(self.fills.sum()),
            "limits":"Geometric estimate only, not an engraving success prediction. Corners may flag even on broad shapes. Taper contact varies with technique; open white gaps can be approached from beyond the canvas. Check the real transfer and test material."
        }

def analyze(black,fit,width_mm,basis,engrave_white=False):
    if not math.isfinite(width_mm) or width_mm<=0:raise ValueError("Set a positive contact width.")
    black=np.asarray(black,bool)
    if black.shape!=(fit.source_size[1],fit.source_size[0]):
        raise ValueError("Artwork and print scale do not match.")
    ink=~black if engrave_white else black.copy()
    sy,sx=fit.sampling_mm;sampling=sy,sx;r=width_mm/2
    border=inside_distance(ink,sampling)
    open_ink=round_reach(ink,border,r,sampling)
    narrow=ink & ~open_ink
    gap=~ink
    # Only on-canvas centers; ignore exterior white far from black. A caution
    # indicator, not an automatic removal mask or a semantic contour classifier.
    gap_dist=distance_to(ink,sampling)
    open_gap=round_reach(gap,gap_dist,r,sampling)
    narrow_gap=gap & ~open_gap & (gap_dist<=r)
    contour=(ink & ~narrow & (border<=width_mm))
    fill=ink & ~narrow & ~contour
    return Result(ink,narrow,narrow_gap,contour,fill,width_mm,sampling,fit.artwork_mm,basis,engrave_white)

def overlay(result,show_ink=True,show_gap=True):
    rgb=np.asarray(image_of(result.ink)).copy()
    if show_ink:rgb[result.narrow_ink]=(226,72,36)  # orange/red
    if show_gap:rgb[result.narrow_gap]=(0,157,192) # cyan
    return Image.fromarray(rgb,"RGB")

def layer_map(result,contours=True,fills=True,detail=True):
    rgb=np.full((*result.ink.shape,3),255,dtype=np.uint8)
    if fills:rgb[result.fills]=(35,39,48)
    if contours:rgb[result.contours]=(177,113,37)
    if detail:rgb[result.narrow_ink]=(186,44,123)
    return Image.fromarray(rgb,"RGB")

def grow(ink,amount_mm,sampling):
    """Positive amount expands black, negative retreats black, per side."""
    if not math.isfinite(amount_mm):raise ValueError("Invalid offset.")
    ink=np.asarray(ink,bool)
    if amount_mm>0:return distance_to(ink,sampling)<=amount_mm
    if amount_mm<0:return ink & (inside_distance(ink,sampling)>-amount_mm)
    return ink.copy()

def material_preview(black,material,engrave_white=False):
    """Flat, illustrative value/palette proof. It is not optics or depth simulation."""
    categories={
      "Clear glass / dark backing":((22,33,41),(224,238,240)),
      "Black ceramic":((23,22,26),(203,205,211)),
      "Mirror":((111,132,149),(236,240,243)),
      "Wood":((219,178,126),(75,45,27)),
      "Bone / ivory tone":((237,221,187),(116,75,47)),
    }
    if material not in categories:raise ValueError("Unknown preview material.")
    bg,mark=categories[material]
    ink=~black if engrave_white else black
    rgb=np.zeros((*ink.shape,3),np.uint8)
    rgb[:]=bg;rgb[ink]=mark
    return Image.fromarray(rgb,"RGB")
