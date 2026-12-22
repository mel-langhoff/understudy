import json
import pytest
from PIL import Image,ImageDraw
from understudy2 import training_set as t
from understudy2.tutor_engine import archive

def add(root,color,state,ink=10):
    src=Image.new("RGB",(80,40),color)
    dst=Image.new("RGB",(80,40),"white")
    ImageDraw.Draw(dst).rectangle((0,0,ink,20),fill="black")
    return archive(root,src,dst,"test",state)[0]

def test_splits(tmp_path):
    add(tmp_path,"red","Approved")
    add(tmp_path,"blue","Approved")
    add(tmp_path,"blue","Benchmark",20)
    add(tmp_path,"black","Rejected")
    add(tmp_path,"green","Review")
    out,summary=t.build(tmp_path)
    assert summary["train"]==summary["benchmark"]==summary["withheld"]==1
    a,b=[json.loads((out/group/"pairs.jsonl").read_text()) for group in ["train","benchmark"]]
    assert a["source_id"]!=b["source_id"]
    with Image.open(out/"train"/a["source"]) as im:
        assert im.size==(512,512) and im.getpixel((0,0))==(255,255,255)
    assert (out/"train"/a["target"]).with_suffix(".txt").exists()
    assert (out/"review.html").is_file()
    assert t.build(tmp_path)[0]!=out

def test_no_approved(tmp_path):
    add(tmp_path,"red","Benchmark")
    with pytest.raises(ValueError):
        t.build(tmp_path)

def test_corrupt(tmp_path):
    f=add(tmp_path,"red","Approved")
    Image.new("RGB",(80,40),"white").save(f/"target.png")
    with pytest.raises(ValueError):
        t.build(tmp_path)
    assert not list((tmp_path/"exports").iterdir())
