"""Portable, editable Finishing Room sessions, without flattening layer data."""
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from tempfile import NamedTemporaryFile
import json
from PIL import Image
from .finishing import Edit, LayerStack

def save(stack,path):
    path=Path(path)
    with NamedTemporaryFile(dir=path.parent,delete=False) as f: temp=Path(f.name)
    def put(z,name,im):
        stream=BytesIO(); im.save(stream,"PNG"); z.writestr(name,stream.getvalue())
    try:
        with ZipFile(temp,"w",ZIP_DEFLATED) as z:
            put(z,"base.png",stack.base)
            records=[]
            for i,e in enumerate(stack.layers):
                data=dict(name=e.name,box=e.box,operation=e.operation,amount=e.amount,enabled=e.enabled)
                if e.patch is not None:
                    data["patch"]=f"patch-{i}.png"; put(z,data["patch"],e.patch)
                records.append(data)
            z.writestr("session.json",json.dumps({"version":1,"layers":records}))
        temp.replace(path)
    finally:temp.unlink(missing_ok=True)

def load(path):
    with ZipFile(path) as z:
        def image(name):
            if z.getinfo(name).file_size>100_000_000:raise ValueError("Image entry too large.")
            with Image.open(BytesIO(z.read(name))) as im:return im.convert("RGB")
        data=json.loads(z.read("session.json"))
        if data.get("version")!=1 or len(data["layers"])>1000:raise ValueError("Unsupported session.")
        stack=LayerStack(image("base.png"))
        for i,item in enumerate(data["layers"]):
            p=item.get("patch")
            if p is not None and p!=f"patch-{i}.png":raise ValueError("Invalid patch entry.")
            edit=Edit(str(item["name"]),tuple(item["box"]),str(item["operation"]),int(item["amount"]),
                      bool(item["enabled"]),image(p) if p else None)
            stack.append(edit)
        stack._undo.clear()
        stack.render() # fail before replacing a live session
        return stack
