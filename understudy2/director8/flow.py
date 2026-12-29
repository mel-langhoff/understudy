"""Small tested helpers for the streamlined Director interface."""
from pathlib import Path
from .portrait import validate_pairs

def click_index(boxes,xy):
    x,y=xy
    hits=[(w*h,i) for i,(bx,by,w,h) in enumerate(boxes) if bx<=x<bx+w and by<=y<by+h]
    return min(hits)[1] if hits else None

def toggle_pair(proposals,selected,index,photo_size,base_size):
    if not 0<=index<len(proposals):raise ValueError("Face not found.")
    next_=set(selected)
    if index in next_:next_.remove(index)
    else:next_.add(index)
    if next_:validate_pairs([proposals[i] for i in sorted(next_)],photo_size,base_size)
    return next_

def projected_box(source,photo_size,base_size):
    if abs((photo_size[0]/photo_size[1])/(base_size[0]/base_size[1])-1)>.02:return None
    x,y,w,h=source; sx=base_size[0]/photo_size[0];sy=base_size[1]/photo_size[1]
    x1,y1=round(x*sx),round(y*sy);x2,y2=round((x+w)*sx),round((y+h)*sy)
    if min(x2-x1,y2-y1)<12:return None
    return [x1,y1,x2-x1,y2-y1]

def makeup_candidates(parent,remembered=""):
    parent=Path(parent)
    choices=[Path(remembered)] if remembered else []
    choices.extend(parent/n for n in ("makeup_department","makeup-department","Makeup-Department","Makeup Department"))
    # Only inspect immediate project directories, not a recursive computer scan.
    try:choices.extend(p for p in parent.iterdir() if p.is_dir() and "makeup" in p.name.lower())
    except OSError:pass
    seen=set()
    for p in choices:
        p=p.resolve()
        if p in seen:continue
        seen.add(p)
        if all((p/n).is_file() for n in (".venv/Scripts/python.exe","models/face_landmarker.task","makeup_department/face_workflow.py","makeup_department/landmarks/face_map.py")):
            yield p

def display_status(record):
    status=record.get("status","")
    count=len(record.get("candidates",[]))
    if status=="complete_manual_review":return "Ready to compare. Keep the version you like."
    if status=="cancelled":return "Stopped. "+("Completed takes are still available." if count else "Your previous artwork is unchanged.")
    if status=="failed_or_partial":return "Some work could not finish. "+("Review the saved takes." if count else "Previous artwork is unchanged.")+" "+str(record.get("error",""))
    return str(status)
