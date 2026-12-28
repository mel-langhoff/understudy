"""Read actual server schema before enabling a second source-derived reference."""
def supports_guide(schema):
    try:return _supports(schema)
    except (AttributeError,TypeError,ValueError,KeyError):return False

def _supports(schema):
    inp=schema.get("ReferenceMultiLatent",{}).get("input",{})
    direct={**inp.get("required",{}),**inp.get("optional",{})}
    if "images.image1" in direct:
        value=direct["images.image1"]
        return bool(value and value[0]=="IMAGE")
    for block in ("required","optional"):
        spec=inp.get(block,{}).get("images")
        if not spec or spec[0]!="COMFY_AUTOGROW_V3" or len(spec)<2:continue
        t=spec[1].get("template",{});names=t.get("names",[])
        fields=t.get("input",{})
        im=fields.get("required",{}).get("image") or fields.get("optional",{}).get("image")
        if ({"image0","image1"}.issubset(names) or t.get("prefix")=="image") and im and im[0]=="IMAGE" and t.get("min",0)<=2<=t.get("max",len(names)):return True
    return False
