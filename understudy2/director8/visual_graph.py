"""Only explicit second-reference graph links; no model loading or global mutation."""
from copy import deepcopy
from .klein_core import validate_graph
from .mage_core import MAGE,KLEIN

def extend_graph(g,engine,swatch,schema):
    graph=deepcopy(g); s=deepcopy(schema)
    if "90" in graph:raise RuntimeError("Unexpected graph node collision")
    graph["90"]={"class_type":"LoadImage","inputs":{"image":swatch}}
    if engine==MAGE:
        if graph["5"]["class_type"]!="TextEncodeMageFlowEdit" or graph["5"]["inputs"].get("images.image_1")!=["4",0]:
            raise RuntimeError("Unexpected Mage source role")
        inp=s["TextEncodeMageFlowEdit"]["input"]
        direct={**inp.get("required",{}),**inp.get("optional",{})}
        if "images.image_2" in direct:
            if direct["images.image_2"][0]!="IMAGE":raise RuntimeError("Mage second slot is not IMAGE")
        else:
            found=False
            for section in ("required","optional"):
                spec=inp.get(section,{}).get("images")
                if spec and spec[0]=="COMFY_AUTOGROW_V3":
                    t=spec[1]["template"]; names=t.get("names",[])
                    r=t.get("input",{}); im=r.get("required",{}).get("image") or r.get("optional",{}).get("image")
                    if not {"image_1","image_2"}.issubset(names) or not im or im[0]!="IMAGE" or t.get("min",0)>2 or t.get("max",len(names))<2:
                        raise RuntimeError("Installed Mage does not advertise two image slots")
                    del inp[section]["images"];inp.setdefault("optional",{}).update({"images.image_1":im,"images.image_2":im});found=True
            if not found:raise RuntimeError("Installed Mage does not advertise second image slot")
        graph["5"]["inputs"]["images.image_2"]=["90",0]
    elif engine==KLEIN:
        if any(n in graph for n in ("91","92","93")):raise RuntimeError("Unexpected graph node collision")
        if graph["11"]["class_type"]!="CFGGuider" or graph["11"]["inputs"]["positive"]!=["9",0] or graph["11"]["inputs"]["negative"]!=["10",0]:
            raise RuntimeError("Unexpected Klein source role")
        for nid in ("9","10"):
            if graph[nid]["class_type"]!="ReferenceLatent" or graph[nid]["inputs"]["latent"]!=["6",0]:raise RuntimeError("Unexpected Klein source reference")
        graph["91"]={"class_type":"VAEEncode","inputs":{"pixels":["90",0],"vae":["3",0]}}
        for nid,prior in (("92","9"),("93","10")):
            graph[nid]={"class_type":"ReferenceLatent","inputs":{"conditioning":[prior,0],"latent":["91",0]}}
        graph["11"]["inputs"].update(positive=["92",0],negative=["93",0])
    else:raise ValueError("Unsupported visual engine")
    validate_graph(graph,s)
    return graph
