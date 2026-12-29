"""Find a preview source without starting a generation or modifying Studio."""
from . import detail10 as core

def select_source(root,source,raw,original_take,record,bypass,edge,matcher=None):
    if raw is not None:
        image=original_take if bypass and original_take is not None else raw
        return image.copy(),record or {},None,'Current illustration',bool(bypass)
    try:
        r,im=(matcher or core.matching)(root,source)
        return im.copy(),r,(r,im),'Matching saved illustration',False
    except ValueError:
        from .engine import prepare
        image,_=prepare(source.convert('RGB'),edge)
        return image,{},None,'Original photograph · no AI illustration',False
