"""Local feedback database. No source images, file paths, tokens or cloud calls."""
from __future__ import annotations
import os
from pathlib import Path
import re
import sqlite3
from .engine import STYLE_PRESETS, ISSUES

def default_db():
    root=Path(os.getenv("LOCALAPPDATA",Path.home()/".local/share"))
    return root/"UnderstudyArtisticIntelligence"/"feedback.sqlite3"

def connect(path):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path)
    db.execute("""CREATE TABLE IF NOT EXISTS feedback (
      id INTEGER PRIMARY KEY, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
      style TEXT NOT NULL, source_sha TEXT NOT NULL, stencil_sha TEXT NOT NULL,
      issue TEXT NOT NULL, note TEXT NOT NULL,
      UNIQUE(style,source_sha,stencil_sha,issue))""")
    return db

def remember(path,report,issue,note):
    style=report.get("style")
    source=report.get("source_sha256","")
    stencil=report.get("stencil_sha256","")
    if style not in STYLE_PRESETS or issue not in ISSUES or not all(isinstance(x,str) and re.fullmatch("[0-9a-f]{64}",x) for x in (source,stencil)):
        raise ValueError("Invalid assessment or issue")
    if not isinstance(note,str) or len(note)>1500:
        raise ValueError("Feedback is limited to 1500 characters")
    db=connect(path)
    try:
        with db:
            db.execute("""INSERT INTO feedback (style,source_sha,stencil_sha,issue,note)
                       VALUES(?,?,?,?,?) ON CONFLICT(style,source_sha,stencil_sha,issue)
                       DO UPDATE SET note=excluded.note, created_at=CURRENT_TIMESTAMP""",
                       (style,source,stencil,issue,note))
    finally:db.close()

def counts(path,style):
    if style not in STYLE_PRESETS:raise ValueError("Invalid style")
    if not Path(path).exists():return {}
    db=connect(path)
    try:
        return dict(db.execute("SELECT issue, COUNT(*) FROM feedback WHERE style=? GROUP BY issue",(style,)))
    finally:db.close()

def list_feedback(path,style):
    if style not in STYLE_PRESETS:raise ValueError("Invalid style")
    if not Path(path).exists():return []
    db=connect(path)
    try:
        return [{"id":a,"issue":b,"note":c,"created_at":d} for a,b,c,d in
                db.execute("SELECT id,issue,note,created_at FROM feedback WHERE style=? ORDER BY id DESC",(style,))]
    finally:db.close()

def save_lesson(path,report,note):
    """Explicit user-authored teaching point; never save a model reply as a lesson."""
    style=report.get("style");source=report.get("source_sha256","");stencil=report.get("stencil_sha256","")
    note=note.strip() if isinstance(note,str) else ""
    if style not in STYLE_PRESETS or not 1<=len(note)<=1200 or not all(isinstance(x,str) and re.fullmatch("[0-9a-f]{64}",x) for x in (source,stencil)):
        raise ValueError("Invalid artistic lesson")
    db=connect(path)
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS lessons (
                id INTEGER PRIMARY KEY, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                style TEXT NOT NULL, source_sha TEXT NOT NULL, stencil_sha TEXT NOT NULL,
                note TEXT NOT NULL, UNIQUE(style,note))""")
            db.execute("INSERT OR IGNORE INTO lessons(style,source_sha,stencil_sha,note) VALUES (?,?,?,?)",
                       (style,source,stencil,note))
    finally:db.close()

def lessons(path,style):
    if style not in STYLE_PRESETS:raise ValueError("Invalid style")
    if not Path(path).exists():return []
    db=connect(path)
    try:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lessons'").fetchone():return []
        return [{"id":a,"note":b,"created_at":c} for a,b,c in db.execute(
            "SELECT id,note,created_at FROM lessons WHERE style=? ORDER BY id DESC",(style,))]
    finally:db.close()

def relevant_lessons(path,style,question,limit=5):
    # Simple lexical retrieval: favor overlapping terms, then newer approved lessons.
    words=set(re.findall(r"[\w'-]{3,}",question.lower()))
    rows=lessons(path,style)
    ranked=sorted(rows,key=lambda r:(len(words & set(re.findall(r"[\w'-]{3,}",r["note"].lower()))),r["id"]),reverse=True)
    return ranked[:max(0,min(5,limit))]

def forget_lesson(path,style,lesson_id):
    if style not in STYLE_PRESETS or not isinstance(lesson_id,int) or lesson_id<1:return False
    if not Path(path).exists():return False
    db=connect(path)
    try:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lessons'").fetchone():return False
        with db:return db.execute("DELETE FROM lessons WHERE style=? AND id=?",(style,lesson_id)).rowcount==1
    finally:db.close()
