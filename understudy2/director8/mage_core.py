"""Mage-Flow native reference conditioning, based on official ComfyUI template."""
from .klein_core import graph, validate_graph, dimensions
from copy import deepcopy

KLEIN = "Klein 4B FP8"
MAGE = "Mage-Flow-Edit Turbo"
ENGINES = (KLEIN, MAGE)
MAGE_UNET = "mage_flow_edit_turbo_int8_convrot.safetensors"
MAGE_VAE = "mage_flow_vae_bf16.safetensors"
ENCODERS = ("qwen3vl_4b_int8_convrot.safetensors", "qwen3vl_4b_bf16.safetensors")
MAGE_NAMES = {"1":"Loading Mage model","2":"Loading Qwen vision encoder","3":"Loading Mage VAE","4":"Reading reference","5":"Encoding edit instruction and image","14":"Generating stencil","15":"Decoding stencil","16":"Saving image"}

def mage_dimensions(width,height,edge):
    # Keep the short side in Mage's published training range by default.
    return dimensions(width,height,max(edge,round(512*max(width,height)/min(width,height)/16)*16))

def mage_graph(image,prompt,width,height,seed,prefix,schema):
    if not prompt.strip() or min(width,height)<16 or width%16 or height%16 or not 0<=seed<2**64:
        raise ValueError("Invalid Mage prompt, dimensions or seed")
    required = schema.get("CLIPLoader",{}).get("input",{}).get("required",{})
    if "mage" not in required.get("type",[[]])[0] or "TextEncodeMageFlowEdit" not in schema:
        raise RuntimeError("This ComfyUI build does not advertise native Mage support. Do not download weights yet. See README.")
    choices = required.get("clip_name",[[]])[0]
    encoder = next((x for name in ENCODERS for x in choices if x.replace("\\","/").split("/")[-1]==name),None)
    if not encoder:
        raise RuntimeError("No compatible Qwen3-VL filename advertised. Reuse the existing INT8 encoder or install the official BF16 encoder explicitly.")
    def n(kind,**inputs):return {"class_type":kind,"inputs":inputs}
    return {
      "1":n("UNETLoader",unet_name=MAGE_UNET,weight_dtype="default"),
      "2":n("CLIPLoader",clip_name=encoder,type="mage",device="default"),
      "3":n("VAELoader",vae_name=MAGE_VAE),
      "4":n("LoadImage",image=image),
      "5":n("TextEncodeMageFlowEdit",clip=["2",0],prompt=prompt,negative_prompt="",vae=["3",0],**{"images.image_1":["4",0]},width=width,height=height,batch_size=1),
      "14":n("KSampler",model=["1",0],positive=["5",0],negative=["5",1],latent_image=["5",2],seed=seed,steps=4,cfg=1.0,sampler_name="euler",scheduler="simple",denoise=1.0),
      "15":n("VAEDecode",samples=["14",0],vae=["3",0]),
      "16":n("SaveImage",images=["15",0],filename_prefix=prefix)
    }

def validation_schema(schema):
    """Expand advertised V3 autogrow template for our one flat image link."""
    schema=deepcopy(schema)
    inp=schema.get("TextEncodeMageFlowEdit",{}).get("input",{})
    for section in ("required","optional"):
        spec=inp.get(section,{}).get("images")
        if spec and spec[0]=="COMFY_AUTOGROW_V3":
            template=spec[1].get("template",{})
            if "image_1" not in template.get("names",[]) or template.get("min",0)>1:
                raise RuntimeError("Unsupported Mage image autogrow template")
            raw=template.get("input",{})
            image_spec=raw.get("required",{}).get("image") or raw.get("optional",{}).get("image")
            if not image_spec or image_spec[0]!="IMAGE":
                raise RuntimeError("Mage image template is not an IMAGE input")
            del inp[section]["images"]
            inp.setdefault("optional",{})["images.image_1"]=image_spec
    return schema

def build_graph(engine,image,prompt,width,height,seed,prefix,schema):
    g = mage_graph(image,prompt,width,height,seed,prefix,schema) if engine==MAGE else graph(image,prompt,width,height,seed,prefix)
    validate_graph(g,validation_schema(schema) if engine==MAGE else schema)
    return g
