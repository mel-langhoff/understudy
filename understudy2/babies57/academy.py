"""Review the user's existing Volume 3 photo/stencil library; never auto-approve."""
from pathlib import Path, PurePosixPath
import hashlib
import io
import json
import os
import tempfile
import zipfile
from PIL import Image
from .studio import binary,sha

def safe_member(z,name):
    p=PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or "\\" in name:raise ValueError("Unsafe archive member")
    info=z.getinfo(name)
    if info.file_size>16*1024*1024:raise ValueError("Unexpectedly large dataset member")
    return z.read(info)

def decode_png(raw):
    with Image.open(io.BytesIO(raw)) as im:
        if im.format!="PNG" or im.size!=(512,512) or getattr(im,"n_frames",1)!=1 or "A" in im.getbands() or "transparency" in im.info:
            raise ValueError("Expected single-frame opaque 512x512 PNG.")
        im.load();return im.convert("RGB")

class Volume:
    def __init__(self,path):
        self.path=Path(path)
        with zipfile.ZipFile(self.path) as z:
            if len(z.namelist())!=len(set(z.namelist())):raise ValueError("Archive has duplicate entries.")
            name="Understudy-Vol-3/manifest.json"
            raw=safe_member(z,name)
            self.identity=sha(raw)
            data=json.loads(raw)
            if str(data.get("version"))!="3.0":raise ValueError("Choose the Volume 3 core ZIP, not a contact-sheet ZIP.")
            self.rows=[]
            seen=set()
            for style in data["styles"]:
                i=int(style["style_id"]);label=style["style_name"]
                if not 1<=i<=57:raise ValueError("Style ID out of range.")
                for r in style["references"]:
                    key=f"{i:02d}-{r['category']}"
                    if key in seen:raise ValueError("Duplicate style/category.")
                    seen.add(key)
                    self.rows.append(dict(r,id=key,style_id=i,style=label))
            if len(self.rows)!=342 or len({r["style_id"] for r in self.rows})!=57:
                raise ValueError("Volume 3 reference manifest is incomplete.")
        self.by_id={r["id"]:r for r in self.rows}
    def raw_pair(self,row):
        with zipfile.ZipFile(self.path) as z:
            a=safe_member(z,"Understudy-Vol-3/"+row["photo_path"])
            b=safe_member(z,"Understudy-Vol-3/"+row["path"])
        if sha(a)!=row["photo_sha256"] or sha(b)!=row["sha256"]:raise ValueError("Pair hash mismatch.")
        photo,target=decode_png(a),decode_png(b)
        if not binary(target):raise ValueError("Target is not binary.")
        n=target.convert("L").histogram()[0]/(512*512)
        if not .01<=n<=.85:raise ValueError("Extreme ink coverage rejected by Night School.")
        if photo.tobytes()==target.tobytes():raise ValueError("Identical source and target.")
        return a,b,photo,target
    def audit(self):
        good=[];bad=[]
        for row in self.rows:
            try:self.raw_pair(row);good.append(row["id"])
            except Exception as exc:bad.append({"id":row["id"],"error":str(exc)})
        return dict(verified=len(good),rejected=bad,independent_source_count=len({r["photo_sha256"] for r in self.rows if r["id"] in good}))
    def export_style(self,style,approved,dest):
        # Night School 1.1.2 accepts single-style pair ZIPs. No implicit approvals.
        rows=[r for r in self.rows if r["style"]==style and r["id"] in approved]
        if not rows:raise ValueError("Approve at least one example for this style.")
        dest=Path(dest)
        if dest.exists():raise FileExistsError("Choose a new ZIP filename.")
        dest.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=dest.parent,suffix=".zip");os.close(fd)
        try:
            with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED) as z:
                for row in rows:
                    a,b,photo,target=self.raw_pair(row)
                    key=row["id"]
                    metadata=dict(pair_id=key,source_group_id=row["photo_sha256"],artistic_style=style,
                                  subject_category=row["category"],visual_validation="Artist explicitly approved in 57 Babies.",
                                  source_sha256=row["photo_sha256"],target_sha256=row["sha256"])
                    caption=f"Transform this {row['category']} photograph into a {style} black and white engraving stencil. Preserve likeness, pose, anatomy and composition."
                    z.writestr(key+"/source.png",a);z.writestr(key+"/target.png",b)
                    z.writestr(key+"/metadata.json",json.dumps(metadata,indent=2))
                    z.writestr(key+"/caption.txt",caption)
            # exclusive destination creation; never replace artist's prior dataset.
            with dest.open("xb") as f:
                try:f.write(Path(tmp).read_bytes())
                except BaseException:
                    f.close();dest.unlink(missing_ok=True);raise
        finally:Path(tmp).unlink(missing_ok=True)
        return len(rows)
