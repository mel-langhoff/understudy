"""Local textbook discovery, automatic indexing and opt-out reference retrieval."""
from __future__ import annotations
import contextlib, hashlib, json, logging, re, sqlite3
from pathlib import Path
from .. import knowing as k
from . import catalog
from dataclasses import replace

LOG=logging.getLogger(__name__)
EXT={".pdf",".txt",".md",".markdown"}
MAX_BYTES=100*1024*1024
MAX_CHUNKS=20000

def base(backstage): return Path(backstage)/"output"/"director-librarian"
def inbox(backstage): return Path(backstage)/"alphonse-library"/"inbox"

@contextlib.contextmanager
def db(backstage):
    p=base(backstage);p.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(p/"library.sqlite3",timeout=15)
    conn.row_factory=sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS books(id TEXT PRIMARY KEY,title TEXT NOT NULL,path TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 0,created TEXT DEFAULT CURRENT_TIMESTAMP,kind TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY,book_id TEXT NOT NULL REFERENCES books(id),page INTEGER,chapter TEXT NOT NULL,body TEXT NOT NULL,advice TEXT);
        CREATE TABLE IF NOT EXISTS paths(path TEXT PRIMARY KEY,book_id TEXT NOT NULL REFERENCES books(id));
        CREATE INDEX IF NOT EXISTS idx_chunks_book ON chunks(book_id);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,created TEXT DEFAULT CURRENT_TIMESTAMP,stage TEXT NOT NULL,lesson TEXT NOT NULL,book TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS retrievals(id INTEGER PRIMARY KEY,created TEXT DEFAULT CURRENT_TIMESTAMP,volume TEXT NOT NULL,stage TEXT NOT NULL,report TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS library_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        """)
        # Migrate 1.0 pending books once. Superseded revisions stay disabled.
        # Subsequent user-selected disable settings are never reset.
        with conn:
            if conn.execute("INSERT OR IGNORE INTO library_settings VALUES('auto_activation_v1','1')").rowcount:
                conn.execute("UPDATE books SET enabled=1 WHERE id IN (SELECT book_id FROM paths)")
            yield conn
    finally:conn.close()

def structured_text(text, markdown=False):
    chapter="";buf=[]
    for line in text.splitlines():
        h=re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$",line) if markdown else re.match(r"^\s*((?:chapter|part|section)\s+\S.{0,140})\s*$",line,re.I)
        if h:
            if buf:yield None,chapter,"\n".join(buf)
            chapter=h.group(1).strip()[:200];buf=[]
        else:buf.append(line)
    if buf:yield None,chapter,"\n".join(buf)

def extract(path):
    if path.suffix.lower()==".pdf":
        try:import pymupdf as fitz
        except ImportError:
            try:import fitz
            except ImportError:raise RuntimeError("PDF extraction needs PyMuPDF in the Understudy environment.")
        with fitz.open(path) as doc:
            if doc.needs_pass:raise ValueError("Encrypted PDF; unlock a local copy first.")
            toc=doc.get_toc();chapter=""
            bypage={page:str(title)[:200] for level,title,page in toc if page>0}
            for i,p in enumerate(doc,1):
                chapter=bypage.get(i,chapter)
                yield i,chapter,p.get_text("text",sort=True)
    else:
        yield from structured_text(path.read_text(encoding="utf-8-sig"),path.suffix.lower() in (".md",".markdown"))

def segments(text, size=1200, overlap=150):
    text=re.sub(r"\s+"," ",text).strip()
    start=0
    while start<len(text):
        end=min(len(text),start+size)
        if end<len(text):
            cut=text.rfind(" ",start+size//2,end)
            if cut>start:end=cut
        part=text[start:end].strip()
        if part:yield part
        if end==len(text):break
        start=max(start+1,end-overlap)
        while start<end and text[start-1]!=" ":start+=1

def hash_file(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
    return h.hexdigest()

def import_book(backstage,path,*,index=True):
    path=Path(path).resolve()
    if not path.is_file() or path.suffix.lower() not in EXT:raise ValueError("Select PDF, TXT or Markdown.")
    if path.stat().st_size>MAX_BYTES:raise ValueError("Book exceeds 100 MB limit.")
    digest=hash_file(path)
    with db(backstage) as c:
        existing=c.execute("SELECT id FROM books WHERE id=?",(digest,)).fetchone()
        if existing:
            c.execute("INSERT OR REPLACE INTO paths VALUES(?,?)",(str(path),digest))
            # If a file was replaced by a known revision, revoke the superseded one.
            c.execute("UPDATE books SET enabled=0 WHERE id<>? AND id NOT IN (SELECT book_id FROM paths)",(digest,))
            return {"id":digest,"duplicate":True,"chunks":c.execute("SELECT count(*) FROM chunks WHERE book_id=?",(digest,)).fetchone()[0]}
    entries=[]
    for page,chapter,body in extract(path):
        for part in segments(body):
            ident="LIB-"+digest[:20]+"-"+str(len(entries)+1)
            entries.append((ident,digest,page,chapter,part))
            if len(entries)>MAX_CHUNKS:raise ValueError("Too many passages; split the book.")
    if not entries:raise ValueError("No extractable text. Scanned PDFs need OCR first.")
    if hash_file(path)!=digest:raise ValueError("File changed during import. Try again after the copy finishes.")
    with db(backstage) as c:
        c.execute("INSERT OR IGNORE INTO books(id,title,path,kind,enabled) VALUES(?,?,?,?,1)",(digest,path.stem,str(path),path.suffix.lower()))
        c.executemany("INSERT OR IGNORE INTO chunks(id,book_id,page,chapter,body) VALUES(?,?,?,?,?)",entries)
        c.execute("INSERT OR REPLACE INTO paths VALUES(?,?)",(str(path),digest))
        c.execute("UPDATE books SET enabled=0 WHERE id NOT IN (SELECT book_id FROM paths)")
    if index:
        indexed,reason=index_book(backstage,digest)
    else:indexed,reason=0,"Index deferred"
    return {"id":digest,"duplicate":False,"chunks":len(entries),"indexed":indexed,"reason":reason}

def books(backstage):
    with db(backstage) as c:
        result=[dict(r) for r in c.execute("SELECT b.*,count(ch.id) AS passages FROM books b LEFT JOIN chunks ch ON b.id=ch.book_id GROUP BY b.id ORDER BY b.created DESC,b.title")]
    counts={}
    for r in classified_chunks(backstage):
        count=counts.setdefault(r["book_id"],[0,0])
        count[0]+=int(r["live_eligible"]);count[1]+=int(r["passage_type"]=="diagnostic")
    for r in result:
        study,diagnostic=counts.get(r["id"],[0,0])
        r.update(topic=catalog.book_topic(r["title"]),study_passages=study,diagnostic_passages=diagnostic,excluded=r["passages"]-study,available=study if r["enabled"] else 0)
    return result

def chunks(backstage,book_id=None):
    with db(backstage) as c:
        sql="SELECT ch.*,b.title,b.enabled FROM chunks ch JOIN books b ON ch.book_id=b.id"
        return [dict(r) for r in c.execute(sql+(" WHERE book_id=?" if book_id else "")+" ORDER BY b.title,ch.rowid", (book_id,) if book_id else ())]

def lesson(row,approved=False):
    return k.Lesson("imported",row["id"],row["page"],row["title"]+" — "+row["chapter"],"",(row["advice"] or row["body"]) if approved else row["body"])

def index_book(backstage,book_id):
    if not (k.home(backstage)/"model-ready").is_file():return 0,"Knowing model not prepared; keyword search available."
    rows=chunks(backstage,book_id)
    if not rows:return 0,"No passages"
    try:
        with k.LOCK:
            model=k.load_model(str(k.home(backstage)/"models"))
            # Batch to limit memory.
            for i in range(0,len(rows),128):
                k.vectors(backstage,[lesson(x) for x in rows[i:i+128]],model)
        return len(rows),None
    except Exception as e:return 0,str(e)

def scan(backstage,*,index=True):
    folder=inbox(backstage);folder.mkdir(parents=True,exist_ok=True)
    outcomes=[]
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.is_symlink() or p.suffix.lower() not in EXT:continue
        try:
            with db(backstage) as c:old=c.execute("SELECT book_id FROM paths WHERE path=?",(str(p.resolve()),)).fetchone()
            if old and hash_file(p)==old["book_id"]:continue
            outcomes.append({"file":p.name,**import_book(backstage,p,index=index)})
        except Exception as e:outcomes.append({"file":p.name,"error":str(e)})
    return outcomes

def set_enabled(backstage,book_id,enabled):
    with db(backstage) as c:
        if not c.execute("UPDATE books SET enabled=? WHERE id=?",(int(enabled),book_id)).rowcount:raise ValueError("Unknown book.")

def classified_chunks(backstage,book_id=None):
    return catalog.classify(chunks(backstage,book_id))

def runtime_catalog(backstage,query="",style=None,topic=None):
    resolved=topic or catalog.infer_topic(query)
    if not (base(backstage)/"library.sqlite3").exists():return [],resolved
    return list(catalog.select(classified_chunks(backstage),"study",resolved,style)),resolved

def approved_lessons(backstage,query="",style=None):
    """Compatibility hook: original indexed content, eligible references only."""
    rows,_=runtime_catalog(backstage,query,style)
    return [lesson(r,True) for r in rows]

def instructional_lessons(backstage,style="icon"):
    """Lexical interpreter uses only sanitized instructional excerpts."""
    rows,_=runtime_catalog(backstage,style=style)
    return [replace(lesson(r,True),advice=r["study_excerpt"]) for r in rows]

def resolve_book(backstage,book):
    rows=books(backstage)
    exact=[r for r in rows if r["id"]==book or r["title"].casefold()==book.casefold()]
    matches=exact or [r for r in rows if r["id"].startswith(book.casefold()) or book.casefold() in r["title"].casefold()]
    if len(matches)!=1:raise ValueError("Book not found or ambiguous; use the book ID from status.")
    return matches[0]["id"]

def search(backstage,query,scope="all",semantic=True,*,purpose="study",topic="auto",book=None,include_disabled=False):
    resolved=catalog.infer_topic(query) if topic=="auto" else topic
    if book and scope not in ("all","imported"):raise ValueError("Book selection requires all or imported scope.")
    rows=classified_chunks(backstage,resolve_book(backstage,book) if book else None) if scope in ("all","imported") else []
    eligible=list(catalog.select(rows,purpose,resolved,include_disabled=include_disabled))
    byid={r["id"]:r for r in eligible}
    docs=[lesson(r) for r in eligible]
    if not book and purpose!="diagnostic":
        docs += [d for v in k.search_volumes(backstage) if scope in ("all",v) for d in k.corpus(v)]
    ranked,meta=k.rank(backstage,query,docs,semantic=semantic)
    results=[]
    for doc,signals in catalog.rerank(ranked,byid,resolved)[:30]:
        item={"volume":doc.volume,"title":doc.title,**doc.entry(),**signals}
        r=byid.get(doc.id)
        if r:
            item.update({key:r[key] for key in ("book_id","topic","passage_type","live_eligible","lesson_title","enabled")})
            if purpose=="study":item["advice"]=r["study_excerpt"]
        else:item.update(passage_type="built-in",live_eligible=True)
        results.append(item)
    return {**meta,"routing_topic":resolved,"purpose":purpose,"imported_candidates":len(eligible),"imported_filtered":len(rows)-len(eligible),"results":results}

def record(backstage,stage,lesson_id):
    with db(backstage) as c:
        r=c.execute("SELECT book_id FROM chunks WHERE id=?",(lesson_id,)).fetchone()
        if r:c.execute("INSERT INTO events(stage,lesson,book) VALUES(?,?,?)",(stage,lesson_id,r["book_id"]))

def history(backstage):
    with db(backstage) as c:return [dict(r) for r in c.execute("SELECT e.*,b.title FROM events e JOIN books b ON e.book=b.id ORDER BY e.id DESC LIMIT 200")]

def record_trace(backstage,volume,stage,metadata,selected):
    """Bounded history, IDs/ranking metadata only; no query or source image."""
    with db(backstage) as c:
        # Fallback messages may contain filenames; store only the status.
        report={key:metadata[key] for key in ("mode","semantic_matches","keyword_matches","routing_topic") if key in metadata}
        report["fallback"]=bool(metadata.get("fallback_reason"))
        report["selected"]=selected
        c.execute("INSERT INTO retrievals(volume,stage,report) VALUES(?,?,?)",(volume,stage,json.dumps(report,ensure_ascii=False)))
        c.execute("DELETE FROM retrievals WHERE id NOT IN (SELECT id FROM retrievals ORDER BY id DESC LIMIT 500)")

def retrieval_history(backstage):
    with db(backstage) as c:
        return [dict(id=r["id"],created=r["created"],volume=r["volume"],stage=r["stage"],**json.loads(r["report"])) for r in c.execute("SELECT * FROM retrievals ORDER BY id DESC LIMIT 200")]
