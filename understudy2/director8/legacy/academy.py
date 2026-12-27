"""Offline, explicit artist-approved curriculum. No model training or downloads."""
import base64,hashlib,io,json,re,sqlite3,subprocess,sys,uuid
from pathlib import Path
from contextlib import contextmanager
from PIL import Image,ImageOps

MATERIALS=("general","glass","wood","ceramic","paper","bone")
STYLES=("general","Icon","Noir","Fine contour","Woodcut","Stippling","Art Nouveau","Art Deco")
PROFILES=("general","portrait","animal","scene")
MAX_DOC=32*1024*1024
MAX_PACK=64*1024*1024
SEEDS=[
("binary","general","general","general","For two-tone stencils, lighter shadows mean smaller black shapes and more white space, never gray shading."),
("likeness","general","general","general","Preserve the subject's original expression, silhouette, anatomy, pose and proportions. Do not invent features or accessories."),
("letters","general","general","general","Preserve exact visible lettering. If the model corrupts it, leave a clean sign area for an explicit manual typography repair; never invent words."),
("glass","glass","general","general","Favor coherent smooth shapes and readable lines at final print size. Simplify minute jewelry and texture; retain characteristic facial details."),
("wood","wood","general","general","Favor clear contours and separable shadow regions. Avoid unnecessary microscopic marks that disappear in transfer."),
("ceramic","ceramic","general","general","Prioritize clean contours and manageable detail at final transfer size; keep important features readable."),
("paper","paper","general","general","Use clear print-like shapes and intentional negative space; retain readable focal detail."),
("bone","bone","general","general","Favor simple legible shapes scaled to the chosen surface and preserve the artist's intended composition."),
("animal","general","animal","general","Suggest fur with selective lines, not every strand. Preserve pupils, nose, muzzle, ears and gentle original expression."),
("icon","general","general","Icon","Use deliberate connected shadows, selective variable-width lines and clean negative space. Avoid coloring-book outlines or excessive texture."),
("woodcut","general","general","Woodcut","Build bold coherent shadow masses and selective carved highlights; avoid accidental speckles."),
("noir","general","general","Noir","Use dramatic black shadow masses without sacrificing recognizable facial features."),
("contour","general","general","Fine contour","Use economical clean contours and limited black areas; do not impose heavy dramatic shadows."),
("stipple","general","general","Stippling","Intentional discrete dots may be appropriate; distinguish them from accidental speckle. Keep only black and white."),
]
def uid():return uuid.uuid4().hex
def sha(b):return hashlib.sha256(b).hexdigest()
def text(v,n=2000):
    if not isinstance(v,str) or not 1<=len(v.strip())<=n:raise ValueError(f"Text must contain 1–{n} characters")
    return v.strip()
def scope(material,profile,style):
    if material not in MATERIALS or profile not in PROFILES or style not in STYLES:raise ValueError("Unknown material, subject or style")
def tokens(q):
    return list(dict.fromkeys(re.findall(r"[\w]+",q.lower(),re.UNICODE)))[:30]
def query(q):
    return " OR ".join('"'+w.replace('"','""')+'"' for w in tokens(q) if len(w)>2)
def read_pages(path,python=None):
    p=Path(path)
    if p.stat().st_size>MAX_DOC:raise ValueError("Document exceeds 32 MiB import limit")
    if p.suffix.lower() in (".txt",".md"):
        return [(1,p.read_text("utf-8-sig"))]
    if p.suffix.lower()!=".pdf":raise ValueError("Choose PDF, TXT or Markdown")
    # Optional existing extractors only. A separate existing Python is supported.
    if python:
        script=Path(__file__).with_name("pdf_extract.py")
        result=subprocess.run([str(python),"-I",str(script),str(p.resolve())],capture_output=True,timeout=120)
        if result.returncode:raise RuntimeError(result.stderr.decode("utf8",errors="replace")[-2000:])
        return [(int(n),str(t)) for n,t in json.loads(result.stdout)]
    from .pdf_extract import extract
    return extract(p)
def chunks(t):
    # Character windows with overlap; preserve page references and bounded context.
    t=" ".join(t.split())
    for i in range(0,len(t),900):
        s=t[max(0,i-100):i+900]
        if s.strip():yield s

class Academy:
    def __init__(self,path):
        self.path=Path(path).resolve();self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT);
            CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY,title TEXT,hash TEXT UNIQUE,share INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS passages(id TEXT PRIMARY KEY,doc TEXT REFERENCES docs(id) ON DELETE CASCADE,page INTEGER,body TEXT);
            CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(id UNINDEXED,body);
            CREATE TABLE IF NOT EXISTS rules(id TEXT PRIMARY KEY,body TEXT,material TEXT,profile TEXT,style TEXT,enabled INTEGER,share INTEGER,origin TEXT);
            CREATE TABLE IF NOT EXISTS refs(id TEXT PRIMARY KEY,caption TEXT,material TEXT,profile TEXT,style TEXT,verdict TEXT,sha TEXT,photo BLOB,share INTEGER);
            CREATE TABLE IF NOT EXISTS feedback(id TEXT PRIMARY KEY,source TEXT,contract TEXT,kind TEXT,score INTEGER,note TEXT,candidate TEXT,UNIQUE(source,contract,kind,candidate));
            """)
            if not db.execute("SELECT 1 FROM meta WHERE k='seeded'").fetchone():
                db.executemany("INSERT OR IGNORE INTO rules VALUES(?,?,?,?,?,?,?,?)",[(i,b,m,p,s,1,1,"built-in curriculum") for i,m,p,s,b in SEEDS])
                db.execute("INSERT INTO meta VALUES('seeded','1')")
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=10);db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:yield db
        finally:db.close()
    def ingest(self,path,python=None,share=False):
        p=Path(path);pages=read_pages(p,python)
        return self.add_document(p.name,sha(p.read_bytes()),pages,share)
    def add_document(self,title,digest,pages,share=False):
        title=text(title,250);rows=[]
        if not re.fullmatch(r"[0-9a-f]{64}",digest):raise ValueError("Invalid document SHA")
        for n,t in pages:
            if type(n)!=int or n<1 or not isinstance(t,str):raise ValueError("Invalid page")
            rows.extend((uid(),n,c) for c in chunks(t))
            if len(rows)>10000:raise ValueError("Too many extracted passages")
        if not rows:raise ValueError("No searchable text; scanned PDFs require OCR outside this tool.")
        with self.db() as db:
            old=db.execute("SELECT id FROM docs WHERE hash=?",(digest,)).fetchone()
            if old:return old["id"]
            id=uid();db.execute("INSERT INTO docs VALUES(?,?,?,?)",(id,title,digest,int(share)))
            db.executemany("INSERT INTO passages VALUES(?,?,?,?)",[(i,id,n,t) for i,n,t in rows])
            db.executemany("INSERT INTO search VALUES(?,?)",[(i,t) for i,n,t in rows])
        return id
    def documents(self):
        with self.db() as d:return [dict(r) for r in d.execute("SELECT * FROM docs ORDER BY title,id")]
    def delete_document(self,id):
        with self.db() as d:
            d.execute("DELETE FROM search WHERE id IN (SELECT id FROM passages WHERE doc=?)",(id,))
            d.execute("DELETE FROM docs WHERE id=?",(id,))
    def retrieve(self,q,limit=5):
        q=query(q)
        if not q:return []
        with self.db() as d:
            return [dict(r) for r in d.execute("SELECT p.id,p.page,p.body,d.title,d.hash FROM search JOIN passages p ON search.id=p.id JOIN docs d ON d.id=p.doc WHERE search MATCH ? ORDER BY bm25(search),p.id LIMIT ?",(q,max(1,min(10,int(limit)))))]
    def rule(self,body,material="general",profile="general",style="general",id=None,enabled=True,share=False,origin="artist"):
        scope(material,profile,style);body=text(body,500);id=id or uid()
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",id):raise ValueError("Invalid rule ID")
        with self.db() as d:
            d.execute("INSERT INTO rules VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body,material=excluded.material,profile=excluded.profile,style=excluded.style,enabled=excluded.enabled,share=excluded.share,origin=excluded.origin",(id,body,material,profile,style,int(enabled),int(share),text(origin,200)))
        return id
    def rules(self):
        with self.db() as d:return [dict(r) for r in d.execute("SELECT * FROM rules ORDER BY origin='built-in curriculum',id")]
    def disable(self,id):
        with self.db() as d:d.execute("UPDATE rules SET enabled=0 WHERE id=?",(id,))
    def remove_reference(self,id):
        with self.db() as d:d.execute("DELETE FROM refs WHERE id=?",(id,))
    def reference(self,path,caption,verdict,material="general",profile="general",style="general",share=False):
        scope(material,profile,style);caption=text(caption,500)
        if verdict not in ("approved","rejected"):raise ValueError("Choose approved or rejected")
        with Image.open(path) as im:
            im=ImageOps.exif_transpose(im).convert("RGB");im.thumbnail((768,768))
            b=io.BytesIO();im.save(b,"PNG");data=b.getvalue()
        id=uid()
        with self.db() as d:d.execute("INSERT INTO refs VALUES(?,?,?,?,?,?,?,?,?)",(id,caption,material,profile,style,verdict,sha(data),data,int(share)))
        return id
    def references(self,material=None,profile=None,style=None):
        with self.db() as d:
            rows=[dict(r) for r in d.execute("SELECT id,caption,material,profile,style,verdict,sha,share FROM refs ORDER BY id")]
        return [r for r in rows if all(v is None or r[k] in ("general",v) for k,v in (("material",material),("profile",profile),("style",style)))]
    def reference_image(self,id,path):
        with self.db() as d:r=d.execute("SELECT sha,photo FROM refs WHERE id=?",(id,)).fetchone()
        if not r or sha(r["photo"])!=r["sha"]:raise ValueError("Reference missing or changed")
        Path(path).write_bytes(r["photo"]);return Path(path)
    def signature(self):
        with self.db() as d:
            rows={table:[dict(r) for r in d.execute(sql)] for table,sql in (
                ("rules","SELECT * FROM rules WHERE enabled=1 ORDER BY id"),
                ("documents","SELECT id,title,hash FROM docs ORDER BY id"),
                ("references","SELECT id,caption,sha,material,profile,style,verdict FROM refs ORDER BY id"))}
        return sha(json.dumps(rows,sort_keys=True).encode())
    def context(self,direction,material,profile,style):
        scope(material,profile,style)
        rules=[r for r in self.rules() if r["enabled"] and all(r[k] in ("general",v) for k,v in (("material",material),("profile",profile),("style",style)))]
        # Artist rules before curriculum, scoped first. Bounded prompt; record exact effective rules.
        budget=1200;selected=[]
        for r in sorted(rules,key=lambda r:(r["origin"]=="built-in curriculum",-sum(r[k]!="general" for k in ("material","profile","style")),r["id"])):
            if len(r["body"])+3<=budget:
                selected.append(r);budget-=len(r["body"])+3
        passages=self.retrieve(direction+" "+material+" "+style+" "+profile,3)
        refs=self.references(material,profile,style);words=set(tokens(direction))
        refs.sort(key=lambda r:(-len(words&set(tokens(r["caption"]))),r["id"]))
        # One exemplar of either verdict, user-curated and not generation conditioning.
        refs=[r for v in ("approved","rejected") for r in [next((x for x in refs if x["verdict"]==v),None)] if r is not None]
        return {"material":material,"profile":profile,"style":style,"rules":selected,"passages":passages,"references":refs}
    def feedback(self,source,contract,kind,score,note,candidate):
        if type(score)!=int or not 1<=score<=5:raise ValueError("Rating 1–5")
        if not all(re.fullmatch(r"[0-9a-f]{64}",x) for x in (source,contract,candidate)):raise ValueError("Invalid feedback identity")
        id=uid()
        with self.db() as d:d.execute("INSERT INTO feedback VALUES(?,?,?,?,?,?,?) ON CONFLICT(source,contract,kind,candidate) DO UPDATE SET score=excluded.score,note=excluded.note",(id,source,contract,text(kind,100),score,str(note)[:1000],candidate))
    def rankings(self,source_contract,kinds):
        # source_contract is a shared settings+direction+curriculum identity; compare only paired sources.
        groups={k:{} for k in kinds}
        with self.db() as d:
            for r in d.execute("SELECT source,kind,avg(score) score FROM feedback WHERE contract=? GROUP BY source,kind",(source_contract,)):
                if r["kind"] in groups:groups[r["kind"]][r["source"]]=r["score"]
        if len(groups)<2:return []
        common=set.intersection(*(set(g) for g in groups.values()))
        if len(common)<3:return []
        return sorted([{"kind":k,"score":sum(g[s] for s in common)/len(common),"matched":len(common)} for k,g in groups.items()],key=lambda r:(-r["score"],r["kind"]))
    def export(self,path):
        # No feedback/photos/documents by default, only explicit share flags.
        with self.db() as d:
            pack={"schema":1,"rules":[dict(r) for r in d.execute("SELECT * FROM rules WHERE enabled=1 AND share=1")],
                  "documents":[dict(r) for r in d.execute("SELECT * FROM docs WHERE share=1")],
                  "passages":[dict(r) for r in d.execute("SELECT p.* FROM passages p JOIN docs d ON p.doc=d.id WHERE d.share=1")],
                  "references":[]}
            for r in d.execute("SELECT * FROM refs WHERE share=1"):
                item=dict(r);item["photo"]=base64.b64encode(item["photo"]).decode("ascii");pack["references"].append(item)
        raw=json.dumps(pack,ensure_ascii=False,indent=2).encode()
        if len(raw)>MAX_PACK:raise ValueError("Pack too large")
        with Path(path).open("xb") as f:f.write(raw)
    def import_pack(self,path):
        p=Path(path)
        if p.stat().st_size>MAX_PACK:raise ValueError("Pack too large")
        x=json.loads(p.read_text("utf8"))
        if x.get("schema")!=1:raise ValueError("Unsupported curriculum pack")
        # Validate all inputs before committing; new identities, private by default, imported rules disabled.
        rules=[];docs=[];refs=[]
        for r in x["rules"]:
            scope(r["material"],r["profile"],r["style"])
            rules.append((uid(),text(r["body"],500),r["material"],r["profile"],r["style"],0,0,"imported curriculum"))
        for r in x["documents"]:
            if not re.fullmatch(r"[a-f0-9]{64}",r["hash"]):raise ValueError("Bad document hash")
            pp=[(uid(),int(y["page"]),text(y["body"],1000)) for y in x["passages"] if y["doc"]==r["id"]]
            if not pp or any(y[1]<1 for y in pp):raise ValueError("Bad passages")
            docs.append((uid(),text(r["title"],250),r["hash"],pp))
        for r in x["references"]:
            scope(r["material"],r["profile"],r["style"])
            data=base64.b64decode(r["photo"],validate=True)
            if len(data)>4*1024*1024 or sha(data)!=r["sha"] or r["verdict"] not in ("approved","rejected"):raise ValueError("Bad reference")
            with Image.open(io.BytesIO(data)) as im:
                if im.format!="PNG" or max(im.size)>768:raise ValueError("Bad reference dimensions")
                im.verify()
            refs.append((uid(),text(r["caption"],500),r["material"],r["profile"],r["style"],r["verdict"],r["sha"],data,0))
        with self.db() as d:
            d.executemany("INSERT INTO rules VALUES(?,?,?,?,?,?,?,?)",rules)
            for id,title,h,pp in docs:
                if d.execute("SELECT 1 FROM docs WHERE hash=?",(h,)).fetchone():continue
                d.execute("INSERT INTO docs VALUES(?,?,?,0)",(id,title,h))
                d.executemany("INSERT INTO passages VALUES(?,?,?,?)",[(i,id,n,t) for i,n,t in pp])
                d.executemany("INSERT INTO search VALUES(?,?)",[(i,t) for i,n,t in pp])
            d.executemany("INSERT INTO refs VALUES(?,?,?,?,?,?,?,?,?)",refs)
        return {"rules_disabled":len(rules),"documents":len(docs),"references":len(refs)}
