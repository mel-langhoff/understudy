"""Build an offline paired-image snapshot from saved reviews."""
import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from PIL import ImageOps
from .tutor_engine import HOME, records, photo, identity, write

CAPTION = ("Redraw the source as a black and white hand engraving stencil. "
           "Preserve subject count, likeness, expression, proportions and pose. "
           "Use clean variable-width outlines, solid ink and clear white space.")


def build(root, size=512):
    if size not in (512, 768, 1024):
        raise ValueError("Unsupported size")
    rows=records(root)
    hold={r["source"] for _,r in rows if r["state"]=="Benchmark"}
    selected=[]
    withheld=0
    for folder,r in rows:
        if r["state"]=="Approved":
            if r["source"] in hold:
                withheld+=1
                continue
            split="train"
        elif r["state"]=="Benchmark":
            split="benchmark"
        else:
            continue
        selected.append((folder,r,split))
    if not any(split=="train" for _,_,split in selected):
        raise ValueError("Save an Approved pair with a different source from any Benchmark.")
    base=root/"exports"
    name=datetime.now().strftime("%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:6]
    work=base/("."+name)
    out=base/name
    work.mkdir(parents=True)
    try:
        groups={"train":[],"benchmark":[]}
        warnings=[]
        for i,(folder,row,split) in enumerate(selected,1):
            print(f"Preparing {i}/{len(selected)}",flush=True)
            src=photo(folder/"source.png")
            dst=photo(folder/"target.png")
            key=identity(src)
            if key!=row["source"]:
                raise ValueError("Source changed since review: "+folder.name[:10])
            if identity(dst)==key:
                raise ValueError("Identical photo and stencil in "+row["origin"]+". Review this pair.")
            stem=folder.name
            if abs(src.width*dst.height/(src.height*dst.width)-1)>.12:
                warnings.append(stem[:10]+"  Check subject alignment (different aspect ratios)")
            if dst.convert("L").getextrema()[0]==dst.convert("L").getextrema()[1]:
                raise ValueError("Solid-color stencil in "+row["origin"]+". Review this pair.")
            paths={}
            for role,image in (("source",src),("target",dst)):
                path=work/split/role/(stem+".png")
                path.parent.mkdir(parents=True,exist_ok=True)
                ImageOps.pad(image,(size,size),color="white").save(path)
                paths[role]=path.relative_to(work/split).as_posix()
            path.with_suffix(".txt").write_text(CAPTION,encoding="utf-8")
            groups[split].append(dict(**paths,caption=CAPTION,source_id=key,category=row["tag"]))
        for split,items in groups.items():
            directory=work/split
            directory.mkdir(exist_ok=True)
            (directory/"pairs.jsonl").write_text("".join(json.dumps(item)+"\n" for item in items),encoding="utf-8")
        summary=dict(train=len(groups["train"]),unique=len({r["source_id"] for r in groups["train"]}),
                     benchmark=len(groups["benchmark"]),withheld=withheld,size=size,warnings=warnings)
        write(work/"summary.json",summary)
        (work/"review.html").write_text("""<!doctype html><meta charset="utf-8"><title>Rehearsal</title>
<style>body{background:#081922;color:#ffde91;font:17px system-ui;max-width:970px;margin:auto;padding:24px}
section{display:grid;grid-template-columns:1fr 1fr;gap:15px}img{width:100%;background:white}h3{margin-top:40px}</style>
<h1>Rehearsal / Pair review</h1><p>Source on the left · Approved stencil on the right. Check framing, alignment and missing details.</p>"""
            +"".join(f'<h3>{split.upper()} · {i}</h3><section><img loading="lazy" src="{split}/{item["source"]}"><img loading="lazy" src="{split}/{item["target"]}"></section>'
                     for split,items in groups.items() for i,item in enumerate(items,1)),encoding="utf-8")
        work.rename(out)
        return out,summary
    except BaseException:
        shutil.rmtree(work,ignore_errors=True)
        raise


if __name__=="__main__":
    import sys
    path,summary=build(HOME,int(sys.argv[1]))
    print(json.dumps(dict(summary,folder=path.name)),flush=True)
