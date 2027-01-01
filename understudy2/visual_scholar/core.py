"""Local reference index. Only SQLite is writable; donor images never enter FLUX."""
from contextlib import contextmanager
from pathlib import Path
import hashlib, io, json, os, re, sqlite3, zipfile
from PIL import Image, ImageOps

EXT={'.png','.jpg','.jpeg','.webp','.bmp','.tif','.tiff'}
SKIP={'.git','.venv','venv','__pycache__','models','training_models','training_runs','checkpoints','output','outputs','holdout','validation','test','tests','node_modules'}
MAX_BYTES=32*1024*1024
MAX_TEXT=256*1024
VERSION=1
ALIASES={'portrait':'portrait','portraits':'portrait','individual human portrait':'portrait','human portrait':'portrait','people':'portrait','animals':'animal','animal':'animal','dog or cat':'animal','pets':'animal','dog':'animal','cat':'animal','couple, family or group portrait':'group','couples':'group','groups':'group','group':'group','family':'group','botanical':'botanical','botanicals':'botanical','flowers':'botanical','architecture':'architecture','landscape':'landscape','landscapes':'landscape','wildlife':'wildlife','object or still life':'object','objects':'object','still life':'object','insects':'insect'}
def norm(s):return ' '.join(str(s or '').lower().replace('_',' ').replace('-',' ').split())
def subject(s):return ALIASES.get(norm(s),norm(s) or 'unknown')
def words(s):return set(re.findall(r'[a-z0-9]+',norm(s)))
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def safe(p,root):
    p=Path(p).resolve()
    if not p.is_relative_to(Path(root).resolve()):raise ValueError('Path outside selected dataset')
    return p
def stamp(p):
    s=Path(p).stat();return [str(Path(p).resolve()),s.st_size,s.st_mtime_ns]
def signature(paths):return digest(json.dumps([stamp(p) for p in paths if p is not None],sort_keys=True))
def read_text(p):
    if not p or not p.is_file():return ''
    if p.stat().st_size>MAX_TEXT:raise ValueError('Metadata exceeds size limit')
    return p.read_text('utf-8-sig')
def obj(t):
    v=json.loads(t) if t else {}
    if not isinstance(v,dict):raise ValueError('Expected metadata object')
    return v
def label(v,n=1000):return v.strip()[:n] if isinstance(v,str) else ''
def image_bytes(b):
    if len(b)>MAX_BYTES:raise ValueError('Image exceeds 32 MiB')
    with Image.open(io.BytesIO(b)) as im:
        if im.width*im.height>32_000_000:raise ValueError('Image too large')
        im=ImageOps.exif_transpose(im).convert('RGBA')
        bg=Image.new('RGBA',im.size,'white');bg.alpha_composite(im)
        out=bg.convert('RGB');out.thumbnail((640,640));return out
def file_bytes(p):
    if p.stat().st_size>MAX_BYTES:raise ValueError('Image too large')
    return p.read_bytes()
def zip_read(z,name,limit):
    i=z.getinfo(name)
    if i.file_size>limit:raise ValueError('Archive member exceeds limit')
    return z.read(i)
def data_path(root):return Path(root)/'backstage/output/visual-scholar/scholar.sqlite3'
@contextmanager
def connect(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=15);db.row_factory=sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys=ON')
        db.executescript("""
        CREATE TABLE IF NOT EXISTS roots(path TEXT PRIMARY KEY,style TEXT NOT NULL,image_only INT NOT NULL);
        CREATE TABLE IF NOT EXISTS containers(root TEXT NOT NULL, path TEXT NOT NULL, sig TEXT NOT NULL, PRIMARY KEY(root,path));
        CREATE TABLE IF NOT EXISTS examples(id TEXT PRIMARY KEY,root TEXT NOT NULL,container TEXT NOT NULL,sig TEXT NOT NULL,kind TEXT NOT NULL,src TEXT,dst TEXT NOT NULL,style TEXT NOT NULL,subject TEXT NOT NULL,caption TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS example_scope ON examples(style,subject);
        CREATE TABLE IF NOT EXISTS ratings(id TEXT,sig TEXT,rating INT NOT NULL CHECK(rating BETWEEN 1 AND 5),note TEXT NOT NULL,PRIMARY KEY(id,sig));
        CREATE TABLE IF NOT EXISTS lessons(id INTEGER PRIMARY KEY,example_id TEXT NOT NULL,sig TEXT NOT NULL,model TEXT NOT NULL,result TEXT NOT NULL,approved TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        yield db;db.commit()
    except BaseException:db.rollback();raise
    finally:db.close()

def row(root,container,sig,kind,src,dst,style,meta,caption):
    # style is set by the artist per dataset, never inferred from a donor subject.
    cat=subject(meta.get('subject_category') or meta.get('category') or meta.get('subject'))
    return (digest(json.dumps([str(root),str(container),kind,dst])),str(root),str(container),sig,kind,src,dst,norm(style),cat,label(caption))

def folder_entries(root,folder,files,style,image_only):
    by={p.stem.lower():p for p in files if p.suffix.lower() in EXT}
    src=by.get('source');dst=by.get('target')
    if dst and (src or image_only):
        meta=folder/'metadata.json';cap=folder/'caption.txt'
        extras=[safe(p,root) for p in (meta,cap) if p.is_file()]
        paths=[safe(p,root) for p in [src,dst] if p]+extras
        sg=signature(paths)
        yield str(folder),sg,lambda: [row(root,folder,sg,'file',str(src) if src else None,str(dst),style,obj(read_text(meta)) if meta.is_file() else {},read_text(cap))]
        return
    if image_only:
        for p in files:
            if p.suffix.lower() not in EXT or p.stem.lower()=='source':continue
            cap=p.with_suffix('.txt');extras=[safe(cap,root)] if cap.is_file() else []
            sg=signature([safe(p,root)]+extras)
            yield str(p),sg,lambda p=p,sg=sg,cap=cap:[row(root,p,sg,'file',None,str(p),style,{},read_text(cap))]
def archive_rows(root,p,sg,style,image_only):
    out=[]
    with zipfile.ZipFile(p) as z:
        names=z.namelist()
        if len(names)>200_000 or len(names)!=len(set(names)):raise ValueError('Ambiguous or oversized ZIP directory')
        lookup=set(names)
        pairs=[]
        for n in names:
            parts=n.split('/')
            if any(x.lower() in SKIP for x in parts[:-1]) or not n.lower().endswith('/target.png'):continue
            prefix=n.rsplit('/',1)[0]+'/'
            a=prefix+'source.png'
            if a in lookup or image_only:pairs.append((a if a in lookup else None,n,prefix))
        consumed={x for a,b,_ in pairs for x in (a,b) if x}
        for a,b,prefix in pairs:
            m=prefix+'metadata.json';c=prefix+'caption.txt'
            meta=obj(zip_read(z,m,MAX_TEXT).decode('utf-8-sig')) if m in lookup else {}
            caption=zip_read(z,c,MAX_TEXT).decode('utf-8-sig') if c in lookup else ''
            out.append(row(root,p,sg,'zip',a,b,style,meta,caption))
        if image_only:
            for n in names:
                if n in consumed or any(x.lower() in SKIP for x in n.split('/')[:-1]) or Path(n).suffix.lower() not in EXT or Path(n).stem.lower()=='source':continue
                c=str(Path(n).with_suffix('.txt')).replace('\\','/')
                out.append(row(root,p,sg,'zip',None,n,style,{},zip_read(z,c,MAX_TEXT).decode('utf-8-sig') if c in lookup else ''))
    return out
def parquet_rows(root,p,sg,style,image_only):
    import pyarrow.parquet as pq
    pf=pq.ParquetFile(p);names=set(pf.schema_arrow.names)
    target='target' if 'target' in names else 'image' if image_only and 'image' in names else None
    source='source' if 'source' in names and target=='target' else None
    if not target or not (source or image_only):raise ValueError('Unsupported parquet columns (expected source/target or image)')
    mp=p.parent.parent/'manifest.json'
    meta=obj(read_text(mp)) if mp.is_file() and mp.resolve().is_relative_to(root if root.is_dir() else root.parent.parent) else {}
    by={str(x.get('id')):x for x in meta.get('pairs',[]) if isinstance(x,dict)}
    cols=[n for n in ('pair_id','instruction','caption','subject_category','category','split') if n in names]
    out=[]
    for g in range(pf.num_row_groups):
        count=pf.metadata.row_group(g).num_rows
        rs=pf.read_row_group(g,columns=cols).to_pylist() if cols else [{} for _ in range(count)]
        for i,r in enumerate(rs):
            m=by.get(str(r.get('pair_id')),{});r={**m,**r}
            if norm(r.get('split')) in ('holdout','validation','test'):continue
            out.append(row(root,p,sg,'parquet',f'{g}:{i}:{source}' if source else None,f'{g}:{i}:{target}',style,r,r.get('caption') or r.get('instruction') or ''))
    return out

def index(db,root,style,image_only=False):
    root=Path(root).expanduser().resolve()
    if not root.exists() or not norm(style):raise ValueError('Choose an existing dataset and explicit style')
    old=db.execute('SELECT * FROM roots WHERE path=?',(str(root),)).fetchone()
    if old and (old['style']!=norm(style) or bool(old['image_only'])!=image_only):raise ValueError('Dataset already registered with a different style or image-only setting')
    db.execute('INSERT OR IGNORE INTO roots VALUES(?,?,?)',(str(root),norm(style),int(image_only)))
    seen=set();issues=[];changed=0;unchanged=0
    def process(key,sg,fn):
        nonlocal changed,unchanged
        seen.add(key)
        previous=db.execute('SELECT sig FROM containers WHERE root=? AND path=?',(str(root),key)).fetchone()
        if previous and previous[0]==sg:unchanged+=1;return
        try:rs=fn()
        except Exception as e:
            # Invalidate old index for a changed, unreadable container. Keep historical ratings/lessons.
            db.execute('DELETE FROM examples WHERE root=? AND container=?',(str(root),key))
            db.execute('DELETE FROM containers WHERE root=? AND path=?',(str(root),key))
            issues.append(f'{key}: {e}');return
        db.execute('DELETE FROM examples WHERE root=? AND container=?',(str(root),key))
        db.executemany('INSERT INTO examples VALUES(?,?,?,?,?,?,?,?,?,?)',rs)
        db.execute('INSERT OR REPLACE INTO containers VALUES(?,?,?)',(str(root),key,sg));changed+=1
    def container(p):
        if p.suffix.lower() not in ('.zip','.parquet'):return
        paths=[p];mp=p.parent.parent/'manifest.json'
        if p.suffix.lower()=='.parquet' and mp.is_file() and mp.resolve().is_relative_to(root if root.is_dir() else root.parent.parent):paths.append(mp)
        sg=signature(paths);fn=archive_rows if p.suffix.lower()=='.zip' else parquet_rows
        process(str(p),sg,lambda:fn(root,p,sg,style,image_only))
    if root.is_file():container(root)
    else:
        def onerror(e):issues.append(str(e))
        for folder,dirs,files in os.walk(root,followlinks=False,onerror=onerror):
            f=Path(folder)
            dirs[:]=sorted(d for d in dirs if d.lower() not in SKIP and not d.startswith('.') and not (f/d).is_symlink() and not getattr(f/d,'is_junction',lambda:False)())
            ps=[f/n for n in sorted(files) if not (f/n).is_symlink()]
            try:
                for key,sg,fn in folder_entries(root,f,ps,style,image_only):process(key,sg,fn)
                for p in ps:container(p)
            except (OSError,ValueError) as e:issues.append(f'{f}: {e}')
    # Remove vanished entries; on a scan error keep unseen entries, which are re-verified on use.
    if not issues:
        for r in db.execute('SELECT path FROM containers WHERE root=?',(str(root),)).fetchall():
            if r[0] not in seen:
                db.execute('DELETE FROM examples WHERE root=? AND container=?',(str(root),r[0]))
                db.execute('DELETE FROM containers WHERE root=? AND path=?',(str(root),r[0]))
    return {'changed':changed,'unchanged':unchanged,'examples':db.execute('SELECT count(*) FROM examples WHERE root=?',(str(root),)).fetchone()[0],'warnings':issues}

def current(e):
    p=Path(e['container']);root=Path(e['root'])
    try:
        safe(p,root)
        if e['kind']=='file':
            dst=safe(e['dst'],root);src=safe(e['src'],root) if e['src'] else None
            if p.is_dir():paths=[x for x in (src,dst) if x]+[safe(p/n,root) for n in ('metadata.json','caption.txt') if (p/n).is_file()]
            else:paths=[dst]+([safe(dst.with_suffix('.txt'),root)] if dst.with_suffix('.txt').is_file() else [])
        else:
            paths=[p];mp=p.parent.parent/'manifest.json'
            if e['kind']=='parquet' and mp.is_file() and mp.resolve().is_relative_to(root if root.is_dir() else root.parent.parent):paths.append(mp)
        return signature(paths)==e['sig']
    except (OSError,ValueError):return False
def search(db,style,category='',query='',limit=10):
    cat=subject(category);q=words(query)
    rows=db.execute('SELECT e.*,r.rating,r.note FROM examples e LEFT JOIN ratings r ON r.id=e.id AND r.sig=e.sig WHERE e.style=? AND coalesce(r.rating,3)>1',(norm(style),)).fetchall()
    scored=[]
    for r in rows:
        if cat!='unknown' and r['subject'] not in (cat,'unknown'):continue
        overlap=len(q & words(r['caption']))
        if q and not overlap:continue
        score=(8 if cat!='unknown' and r['subject']==cat else 0)+overlap*3+(r['rating'] or 3)+(2 if r['src'] else 0)
        scored.append((score,r['id'],r))
    out=[]
    for _,_,r in sorted(scored,key=lambda x:(-x[0],x[1])):
        if current(r):out.append(dict(r))
        if len(out)>=max(1,min(limit,100)):break
    return out
def example(db,id):
    rows=db.execute('SELECT * FROM examples WHERE id LIKE ?',(id+'%',)).fetchall() if re.fullmatch('[a-f0-9]{8,64}',id) else []
    if len(rows)!=1:raise ValueError('Unknown or ambiguous example ID')
    e=dict(rows[0])
    if not current(e):raise ValueError('Dataset changed; index it again')
    return e
def load(e):
    if not current(e):raise ValueError('Example changed; index again')
    p=Path(e['container']);refs=[e['src'],e['dst']] if e['src'] else [e['dst']]
    if e['kind']=='file':bs=[file_bytes(safe(x,e['root'])) for x in refs]
    elif e['kind']=='zip':
        with zipfile.ZipFile(p) as z:bs=[zip_read(z,x,MAX_BYTES) for x in refs]
    elif e['kind']=='parquet':
        import pyarrow.parquet as pq
        a=[x.split(':') for x in refs];g,i=map(int,a[0][:2]);cols=[x[2] for x in a]
        r=pq.ParquetFile(p).read_row_group(g,columns=cols).slice(i,1).to_pylist()[0]
        bs=[]
        for col in cols:
            v=r[col]
            if not isinstance(v,dict) or not isinstance(v.get('bytes'),bytes):raise ValueError('Only embedded Parquet images supported; use original folder for path-backed images')
            bs.append(v['bytes'])
    else:raise ValueError('Unknown locator')
    if not current(e):raise ValueError('Example changed during read')
    return [image_bytes(b) for b in bs]
def rate(db,id,rating,note=''):
    e=example(db,id)
    if type(rating)!=int or not 1<=rating<=5:raise ValueError('Rating must be 1–5')
    db.execute('INSERT OR REPLACE INTO ratings VALUES(?,?,?,?)',(e['id'],e['sig'],rating,label(note,500)))
def approve(db,lesson_id,principle):
    r=db.execute('SELECT * FROM lessons WHERE id=?',(lesson_id,)).fetchone()
    if not r:raise ValueError('Unknown lesson')
    e=example(db,r['example_id'])
    if e['sig']!=r['sig']:raise ValueError('Lesson is stale')
    principle=label(principle,400)
    if not principle:raise ValueError('Review and enter a reusable style principle')
    db.execute('UPDATE lessons SET approved=? WHERE id=?',(principle,lesson_id))
def lessons(db,style,category,limit=4):
    cat=subject(category);out=[]
    rows=db.execute('''SELECT e.*,l.id AS lesson_id,l.approved,r.rating FROM lessons l JOIN examples e ON e.id=l.example_id AND e.sig=l.sig
    LEFT JOIN ratings r ON r.id=e.id AND r.sig=e.sig WHERE e.style=? AND l.approved IS NOT NULL AND coalesce(r.rating,3)>1
    ORDER BY (e.subject=?) DESC,coalesce(r.rating,3) DESC,l.id DESC''',(norm(style),cat)).fetchall()
    seen=set()
    for r in rows:
        if r['subject'] not in (cat,'unknown') or r['id'] in seen or not current(r):continue
        seen.add(r['id']);out.append({'lesson_id':r['lesson_id'],'principle':r['approved']})
        if len(out)>=limit:break
    return out
