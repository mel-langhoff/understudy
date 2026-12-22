"""Offline example archive and small CPU nearest-neighbor ink estimator."""
from pathlib import Path
from PIL import Image, ImageOps, ImageStat, ImageFilter
import json, hashlib, uuid, sys, shutil, math

HOME = Path.home()/".understudy"/"tutor"
PAIRS = Path(__file__).resolve().parents[2]/"backstage"/"datasets"/"paired"
EXT = {".png",".webp",".jpg",".jpeg",".bmp",".tiff",".heif",".heic"}
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass


def write(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp = path.with_name(uuid.uuid4().hex+".tmp")
    temp.write_text(json.dumps(data,indent=2),encoding="utf8")
    temp.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def photo(path):
    with Image.open(path) as im:
        rgba=ImageOps.exif_transpose(im).convert("RGBA")
        return Image.alpha_composite(Image.new("RGBA",rgba.size,"white"),rgba).convert("RGB")


def identity(im):
    return hashlib.sha256(str(im.size).encode()+im.convert("RGB").tobytes()).hexdigest()


def identify(folder):
    if (folder/"source.png").exists() and (folder/"approved.png").exists():
        return folder/"source.png",folder/"approved.png"
    images=sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in EXT)
    if len(images)!=2:
        raise ValueError("Expected two images")
    def score(path):
        im=photo(path)
        im.thumbnail((512,512))
        h=im.convert("L").histogram()
        return (sum(h[:85])+sum(h[235:]))/sum(h)
    a,b=images
    return (a,b) if score(a)<=score(b) else (b,a)


def archive(root, src, target, origin, state="Review", tag="Linework", note="", attempt=None):
    key=identity(src)
    uid=hashlib.sha256((key+identity(target)).encode()).hexdigest()
    folder=root/"lessons"/uid
    if (folder/"record.json").exists():
        return folder,False
    folder.mkdir(parents=True,exist_ok=True)
    src.save(folder/"source.png")
    target.save(folder/"target.png")
    if attempt is not None:
        attempt.save(folder/"attempt.png")
    write(folder/"record.json",dict(source=key,origin=origin,state=state,tag=tag,note=note))
    return folder,True


def scan(root, locations):
    found=0
    issues=[]
    for base in locations:
        if not base.is_dir():
            continue
        for folder in sorted(base.iterdir()):
            if not folder.is_dir() or folder.name.startswith("."):
                continue
            try:
                a,b=identify(folder)
                _,added=archive(root,photo(a),photo(b),str(folder))
                found+=int(added)
            except Exception as exc:
                issues.append(f"{folder.name}: {exc}")
    write(root/"scan.json",dict(added=found,issues=issues))
    return found,issues


def records(root):
    return [(p.parent,read(p)) for p in sorted((root/"lessons").glob("*/record.json"))]


def swap(folder):
    r=read(folder/"record.json")
    if (folder/"attempt.png").exists():
        raise ValueError("Only imported pairs without linked attempts can be swapped.")
    a,b=photo(folder/"target.png"),photo(folder/"source.png")
    dest,new=archive(folder.parents[1],a,b,r["origin"],"Review",r["tag"],r["note"])
    if not new and dest==folder:
        raise ValueError("The two images are identical.")
    if not new:
        other=read(dest/"record.json")
        if other["state"]=="Reversed":
            other["state"]="Review"
            write(dest/"record.json",other)
    r["state"]="Reversed"
    write(folder/"record.json",r)
    return dest


def features(im):
    gray=im.convert("L").resize((96,96))
    stats=ImageStat.Stat(gray)
    hist=gray.histogram()
    return [stats.mean[0]/255,stats.stddev[0]/128,sum(hist[:65])/9216,
            sum(hist[218:])/9216,ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).mean[0]/128]


def ink(im):
    h=im.convert("L").histogram()
    return sum(h[:128])/sum(h)


def predict(model,src):
    x=features(src)
    distances=sorted((math.dist(x,row["features"]),row["ink"]) for row in model["examples"])[:3]
    weights=[1/(d+.025) for d,_ in distances]
    return sum(w*t for w,(_,t) in zip(weights,distances))/sum(weights)


def suggest(model,src,attempt):
    expected=predict(model,src)
    h=attempt.convert("L").histogram()
    total=sum(h)
    # Prefer the existing threshold on ties, especially for already binary stencils.
    return min(range(48,209),key=lambda t:(abs(sum(h[:t])/total-expected),abs(t-128)))


def queue(root):
    rows=records(root)
    hold={r["source"] for _,r in rows if r["state"]=="Benchmark"}
    selected=[]
    for folder,r in rows:
        if r["state"] not in ("Approved","Benchmark"):
            continue
        if r["source"] in hold and r["state"]!="Benchmark":
            continue
        selected.append(dict(id=folder.name,**r))
    if not any(r["state"]=="Approved" for r in selected):
        raise ValueError("Approve at least one distinct training photo outside the benchmark set.")
    uid=uuid.uuid4().hex
    path=root/"queue"/(uid+".json")
    write(path,dict(id=uid,status="Queued",rows=selected))
    return path


def train(root,path):
    job=read(path)
    if job["status"]!="Queued":
        raise ValueError("Job is no longer queued.")
    job["status"]="Running"
    write(path,job)
    dest=root/"versions"/job["id"]
    try:
        current={f.name:r for f,r in records(root)}
        hold={r["source"] for r in current.values() if r["state"]=="Benchmark"}
        groups={}
        bench=[]
        for row in job["rows"]:
            folder=root/"lessons"/row["id"]
            if current.get(row["id"])!={k:v for k,v in row.items() if k!="id"}:
                raise ValueError("Reviews changed. Queue a fresh run.")
            src,goal=photo(folder/"source.png"),photo(folder/"target.png")
            if identity(src)!=row["source"]:
                raise ValueError("Source changed. Review the pair again.")
            if row["state"]=="Benchmark":
                bench.append((row,src,goal,folder))
                continue
            if row["source"] in hold:
                raise ValueError("Benchmark overlap. Queue a fresh run.")
            item=groups.setdefault(row["source"],dict(features=features(src),values=[]))
            item["values"].append(ink(goal))
            out=dest/"prepared"/row["id"]
            out.mkdir(parents=True,exist_ok=True)
            for name,im in [("source",src),("target",goal)]:
                ImageOps.pad(im,(768,768),color="white").save(out/(name+".png"))
        examples=[dict(source=k,features=v["features"],ink=sum(v["values"])/len(v["values"])) for k,v in groups.items()]
        model=dict(id=job["id"],examples=examples,benchmarks=[])
        mean=sum(v["ink"] for v in examples)/len(examples)
        for row,src,goal,folder in bench:
            target=ink(goal)
            guess=predict(model,src)
            result=dict(name=row["origin"],target=target,prediction=guess,
                        error=abs(target-guess),mean_error=abs(target-mean))
            if (folder/"attempt.png").exists():
                attempt=photo(folder/"attempt.png")
                t=suggest(model,src,attempt)
                result.update(threshold=t,default_error=abs(ink(attempt)-target),
                              adjusted_error=abs(ink(attempt.convert("L").point(lambda x:255 if x>=t else 0))-target))
            model["benchmarks"].append(result)
        write(dest/"model.json",model)
        job["status"]="Complete"
    except Exception as exc:
        job.update(status="Failed",error=str(exc))
        raise
    finally:
        write(path,job)


if __name__=="__main__":
    if sys.argv[1]=="scan":
        scan(HOME,[PAIRS,HOME.parent/"approved"])
    elif sys.argv[1]=="train":
        train(HOME,HOME/"queue"/sys.argv[2])
