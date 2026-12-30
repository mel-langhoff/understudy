"""34.2: correction routing, three CPU recipes and region-limited finishing."""
from .director341 import Session as Prior,old
from .proofs341 import render,metrics,box_pixels

class Session(Prior):
    version="34.2"
    def set_region(self,box):
        box_pixels(box,self.raw.size if self.raw else self.photo.size)
        self.region=tuple(box) if box is not None else None
    def compare(self,variant,threshold,width_mm):
        self.verify_pixels(variant)
        results=[]
        for mode in ("Bold","Balanced","Detailed"):
            im,detail=render(self.get(variant),threshold,mode,self.region)
            path=self.folder/f"recipe-{variant}-{mode.lower()}-{old.hashes(im)[:12]}.png"
            im.save(path)
            results.append(dict(path=str(path),**metrics(im,self.material,width_mm),**detail))
        self.data.setdefault("proof_comparisons",[]).append({"variant":variant,"threshold":threshold,"results":results})
        self.save();return results
    def critique(self,variant,threshold,emit,cancel):
        r=super().critique(variant,threshold,emit,cancel)
        r.update(mode=self.proof_mode,region=self.region)
        self.save();return r
