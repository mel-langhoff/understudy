"""Local conversation archive, opt-in cloud management, non-destructive backups."""
import sqlite3, json, re, http.client, ssl, subprocess, shutil, tempfile, uuid
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager, closing

REMOTE = "alphonse:Alphonse-Empire"
def stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
class Archive:
    def __init__(self, backstage):
        self.folder=Path(backstage)/"output/director-greenroom"
        self.folder.mkdir(parents=True,exist_ok=True)
        self.path=self.folder/"conversations.sqlite3"
        with self.db() as d:
            d.executescript("""CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY,title TEXT NOT NULL,updated TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(seq INTEGER PRIMARY KEY AUTOINCREMENT,chat TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,who TEXT NOT NULL,body TEXT NOT NULL,created TEXT NOT NULL);""")
    @contextmanager
    def db(self):
        d=sqlite3.connect(self.path,timeout=8)
        d.execute("PRAGMA foreign_keys=ON")
        try:
            with d: yield d
        finally: d.close()
    def new(self):
        i=uuid.uuid4().hex
        with self.db() as d:d.execute("INSERT INTO chats VALUES(?,?,?)",(i,"New conversation",stamp()))
        return i
    def list(self,q=""):
        with self.db() as d:return d.execute("SELECT id,title FROM chats WHERE instr(lower(title),lower(?)) OR EXISTS(SELECT 1 FROM messages WHERE chat=chats.id AND instr(lower(body),lower(?))) ORDER BY updated DESC,rowid DESC",(q,q)).fetchall()
    def add(self,i,who,body):
        with self.db() as d:
            d.execute("INSERT INTO messages(chat,who,body,created) VALUES(?,?,?,?)",(i,who,body,stamp()))
            if who=="Mel":d.execute("UPDATE chats SET title=? WHERE id=? AND title='New conversation'",(" ".join(body.split())[:65],i))
            d.execute("UPDATE chats SET updated=? WHERE id=?",(stamp(),i))
    def messages(self,i):
        with self.db() as d:return d.execute("SELECT who,body FROM messages WHERE chat=? ORDER BY seq",(i,)).fetchall()
    def history(self,i):
        return [{"role":"user" if w=="Mel" else "assistant","content":b} for w,b in self.messages(i) if w in ("Mel","Alphonse")][-6:]
    def rename(self,i,title):
        if not title.strip():raise ValueError("Title required.")
        with self.db() as d:d.execute("UPDATE chats SET title=? WHERE id=?",(title.strip()[:100],i))
    def delete(self,i):
        with self.db() as d:d.execute("DELETE FROM chats WHERE id=?",(i,))
    def export(self,i,path):
        Path(path).write_text("\n\n".join(w+"\n"+b for w,b in self.messages(i)),encoding="utf-8")

class RunPod:
    def __init__(self,key,connection=http.client.HTTPSConnection):
        if not key.strip() or any(c.isspace() for c in key):raise ValueError("Enter a valid RunPod API key.")
        self.key=key;self.connection=connection
    def request(self,method,path,body=None):
        c=self.connection("api.runpod.io",443,timeout=20,context=ssl.create_default_context())
        try:
            c.request(method,"/v2"+path,json.dumps(body) if body is not None else None,
                      {"Authorization":"Bearer "+self.key,"Content-Type":"application/json","Accept":"application/json"})
            r=c.getresponse()
            if not 200<=r.status<300:raise RuntimeError(f"RunPod HTTP {r.status}. Check console, permissions and availability; do not blindly retry.")
            raw=r.read(1024*1024+1)
            if len(raw)>1024*1024:raise RuntimeError("RunPod response too large.")
            return json.loads(raw) if raw else {}
        finally:c.close()
    @staticmethod
    def pod_id(i):
        if not re.fullmatch(r"[A-Za-z0-9-]{4,64}",i):raise ValueError("Enter the Pod ID, not its name.")
        return i
    def get(self,i):
        obj=self.request("GET","/pods/"+self.pod_id(i))
        if not isinstance(obj,dict) or obj.get("id")!=i:raise RuntimeError("Unexpected Pod response.")
        return {k:obj.get(k) for k in ("id","name","status","actions","cost","gpu","mounts")}
    def action(self,i,action,expected_cost=None):
        if action not in ("start","stop"):raise ValueError("Only start and stop supported.")
        fresh=self.get(i)
        if action not in (fresh.get("actions") or []):raise RuntimeError("Action is not available for this Pod. Refresh the status.")
        if action=="start" and (not isinstance(expected_cost,(int,float)) or fresh.get("cost")!=expected_cost):raise RuntimeError("Pod rate changed or unknown. Refresh and approve again.")
        self.request("POST","/pods/"+self.pod_id(i)+"/action",{"action":action})
        return self.get(i)

def rclone(*args, timeout=90):
    binary=shutil.which("rclone")
    if not binary:raise RuntimeError("rclone is not on PATH. Restart your shell after installing it.")
    r=subprocess.run([binary,*args],capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=timeout,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if r.returncode:raise RuntimeError(f"rclone exited {r.returncode}. Check its local config and permissions; no credentials displayed.")
    return r.stdout
def drive_status():
    return rclone("about","alphonse:")+"\nEmpire folders:\n"+rclone("lsd",REMOTE)
def drive_models():
    return rclone("lsf",REMOTE+"/Models","--dirs-only") or "No model folders found."
def snapshot(archive):
    """Backup only three known SQLite DBs, not config files or secrets."""
    with tempfile.TemporaryDirectory() as td:
        dest=Path(td)
        for name in ("conversations.sqlite3","memory.sqlite3","research.sqlite3"):
            src=archive.folder/name
            if src.is_file():
                with closing(sqlite3.connect(src)) as s, closing(sqlite3.connect(dest/name)) as d:s.backup(d)
        remote=REMOTE+"/Backups/GreenRoom/"+stamp()+"-"+uuid.uuid4().hex[:8]
        rclone("copy",str(dest),remote,"--immutable",timeout=300)
        rclone("check",str(dest),remote,"--one-way",timeout=300)
        return remote
def probe_tunnel():
    c=http.client.HTTPConnection("127.0.0.1",11435,timeout=5)
    try:
        c.request("GET","/api/tags")
        r=c.getresponse()
        if r.status!=200:raise RuntimeError("Tunnel not ready.")
        models=json.loads(r.read(1024*1024)).get("models",[])
        if not any(m.get("name")=="gemma3:27b" for m in models):raise RuntimeError("Tunnel reachable; Gemma 27B not present.")
        return "Gemma 27B reachable via local tunnel."
    finally:c.close()
