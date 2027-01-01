"""Artwork attachment and legacy transcript bridge for the existing Green Room.
No GPU start, generation, or workflow/settings modification.
"""
from pathlib import Path
import hashlib, json
from datetime import datetime, timezone
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from .artistic_intelligence import engine, memory
from .artistic_intelligence.gui import Preview, STYLES, IMAGE_TYPES, ISSUES
from .artistic_intelligence.stencil_chat import chat_reply, MAX_USER, MAX_REPLY

def import_transcripts(archive, directory=None):
    folder=Path(directory) if directory is not None else memory.default_db().parent/"conversations"
    added=0; skipped=0
    if not folder.is_dir():return added,skipped
    with archive.db() as db:
        db.execute("CREATE TABLE IF NOT EXISTS artistic_imports (source TEXT PRIMARY KEY, chat TEXT NOT NULL)")
        for path in sorted(folder.glob("chat-*.json")):
            if path.is_symlink() or not path.is_file():continue
            try:
                if path.stat().st_size>8*1024*1024:raise ValueError("oversized")
                obj=json.loads(path.read_text(encoding="utf8"))
                turns=obj["messages"]; style=obj["style"]
                if obj["schema"]!=1 or style not in engine.STYLE_PRESETS or not isinstance(turns,list) or not turns or len(turns)%2:raise ValueError("schema")
                if any(not isinstance(t,dict) or t.get("role")!=("user" if i%2==0 else "assistant") or not isinstance(t.get("content"),str) or not 1<=len(t["content"])<= (MAX_USER if i%2==0 else MAX_REPLY) for i,t in enumerate(turns)):raise ValueError("turn")
            except (OSError,ValueError,KeyError,TypeError):skipped+=1;continue
            key=path.name
            if db.execute("SELECT 1 FROM artistic_imports WHERE source=?",(key,)).fetchone():continue
            cid="art-"+hashlib.sha256(key.encode()).hexdigest()[:32]
            stamp=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).strftime("%Y%m%d-%H%M%S")
            title="Stencil · "+ " ".join(turns[0]["content"].split())[:82]
            if db.execute("SELECT 1 FROM chats WHERE id=?",(cid,)).fetchone():skipped+=1;continue
            db.execute("INSERT INTO chats VALUES(?,?,?)",(cid,title,stamp))
            db.execute("INSERT INTO messages(chat,who,body,created) VALUES(?,?,?,?)",(cid,"Status","Imported stencil chat. Reattach artwork to continue visual review. Original transcript and artist lessons retained.",stamp))
            db.executemany("INSERT INTO messages(chat,who,body,created) VALUES(?,?,?,?)",[(cid,"Mel" if t["role"]=="user" else "Alphonse",t["content"],stamp) for t in turns])
            db.execute("INSERT INTO artistic_imports VALUES(?,?)",(key,cid));added+=1
    return added,skipped

def complete_history(turns):
    """Only completed, valid alternating pairs; preserve the current general chat."""
    result=[]; pending=None
    for turn in turns:
        if not isinstance(turn,dict):continue
        role=turn.get("role"); body=turn.get("content")
        if not isinstance(body,str) or not body.strip():continue
        if role=="user":pending=body[:MAX_USER]
        elif role=="assistant" and pending is not None:
            result.extend([{"role":"user","content":pending},{"role":"assistant","content":body[:MAX_REPLY]}]);pending=None
    return result[-8:]

class ArtContext:
    def __init__(self,root,status,is_busy):
        self.root=root;self.status=status;self.is_busy=is_busy
        self.db=memory.default_db();self.window=None;self.paths=None;self.report=None;self.latest=""
        self.label=tk.StringVar(value="No artwork attached")
    def clear(self):
        self.paths=None;self.report=None;self.latest="";self.label.set("No artwork attached")
        if self.window is not None:
            try:self.window.destroy()
            except tk.TclError:pass
            self.window=None
    def attach(self):
        if self.is_busy():return
        if self.window is not None and self.window.winfo_exists():self.window.lift();return
        w=tk.Toplevel(self.root);self.window=w;w.title("Attach artwork to Green Room");w.geometry("1080x630");w.minsize(740,460)
        w.configure(bg="#fff8f2");w.transient(self.root)
        values=dict(self.paths or {})
        style=tk.StringVar(value=next((k for k,v in STYLES.items() if self.report and v==self.report["style"]),"Icon"))
        aligned=tk.BooleanVar(value=bool(self.report and self.report["alignment_confirmed_by_user"]))
        lora=tk.StringVar(value=(self.report or {}).get("lora","unknown"))
        top=ttk.Frame(w,padding=10);top.pack(fill="x")
        ttk.Button(top,text="Open run folder",command=lambda:open_run()).pack(side="left",padx=3)
        ttk.Label(top,text="Style").pack(side="left",padx=5)
        ttk.Combobox(top,textvariable=style,values=list(STYLES),state="readonly",width=15).pack(side="left")
        ttk.Checkbutton(top,text="Source and proof aligned",variable=aligned).pack(side="left",padx=6)
        ttk.Label(top,text="LoRA").pack(side="left",padx=5)
        ttk.Combobox(top,textvariable=lora,values=("unknown","on","off"),state="readonly",width=9).pack(side="left")
        previews=ttk.Frame(w,padding=8);previews.pack(fill="both",expand=True)
        widgets={}; names={}
        def set_path(key,path):
            try:widgets[key].load(path)
            except Exception as exc:messagebox.showerror("Image",str(exc),parent=w);return False
            values[key]=Path(path);names[key].set(Path(path).name);return True
        def pick(key):
            path=filedialog.askopenfilename(parent=w,filetypes=IMAGE_TYPES)
            if path:set_path(key,path)
        def open_run():
            folder=filedialog.askdirectory(parent=w,title="Choose a saved Understudy run folder")
            if not folder:return
            folder=Path(folder)
            source=next((folder/n for n in ("prepared.png","source.png") if (folder/n).is_file()),None)
            proof=folder/"proof.png";raw=folder/"raw.png"
            if source is None or not proof.is_file():
                messagebox.showerror("Run folder","Expected prepared.png or source.png, plus proof.png. raw.png is optional.",parent=w);return
            set_path("source",source);set_path("proof",proof)
            if raw.is_file():set_path("raw",raw)
            else:remove_raw()
        def remove_raw():
            values.pop("raw",None); widgets["raw"].original=None;widgets["raw"].redraw();names["raw"].set("Optional")
        for i,(k,title) in enumerate((("source","Original photo"),("raw","Raw FLUX (optional)"),("proof","Stencil proof"))):
            previews.columnconfigure(i,weight=1,uniform="art")
            panel=ttk.Frame(previews,padding=5);panel.grid(row=0,column=i,sticky="nsew")
            ttk.Label(panel,text=title).pack(anchor="w")
            ttk.Button(panel,text="Choose image",command=lambda key=k:pick(key)).pack(fill="x",pady=3)
            widgets[k]=Preview(panel,select_region=k=="proof")
            widgets[k].pack(fill="both",expand=True)
            names[k]=tk.StringVar(value="Optional" if k=="raw" else "Not selected")
            ttk.Label(panel,textvariable=names[k],wraplength=220).pack(fill="x")
            if k in values:set_path(k,values[k])
        previews.rowconfigure(0,weight=1)
        if self.report and self.report.get("roi"):widgets["proof"].roi=tuple(self.report["roi"]);widgets["proof"].redraw()
        bottom=ttk.Frame(w,padding=10);bottom.pack(fill="x")
        ttk.Label(bottom,text="Drag a region on the proof, or leave it unselected for a whole-image review.").pack(anchor="w")
        row=ttk.Frame(bottom);row.pack(fill="x",pady=5)
        ttk.Button(row,text="Clear region",command=widgets["proof"].clear_region).pack(side="left")
        ttk.Button(row,text="Remove raw",command=remove_raw).pack(side="left",padx=5)
        ttk.Button(row,text="Cancel",command=w.destroy).pack(side="right")
        def commit():
            if self.is_busy():return
            if not all(k in values for k in ("source","proof")):messagebox.showerror("Missing artwork","Select the original and matching stencil proof.",parent=w);return
            try:
                st=STYLES[style.get()]
                report=engine.assess(values["source"],values["proof"],style=st,roi=widgets["proof"].roi,aligned=aligned.get(),lora=None if lora.get()=="unknown" else lora.get(),preferences=memory.counts(self.db,st))
                if "raw" in values:
                    engine.read_image(values["raw"]);report["raw_sha256"]=engine.digest(values["raw"])
                self.paths=dict(values);self.report=report;self.latest=""
                self.label.set("Artwork attached · "+("selected region" if report["roi"] else "full proof")+(" · raw included" if "raw" in values else ""))
                self.status.set("Artwork ready. Ask Alphonse a question in this conversation.")
                w.title("Artwork attached · Green Room (close to return to chat)")
            except Exception as exc:messagebox.showerror("Assessment",str(exc),parent=w)
        ttk.Button(row,text="Attach to conversation",command=commit).pack(side="right",padx=6)
    def answer(self,port,model,history,text):
        if not self.paths or not self.report:raise ValueError("No artwork attached")
        return chat_reply(port,model,self.paths["source"],self.paths["proof"],self.report,complete_history(history),text,self.db,raw=self.paths.get("raw"))
    def teach(self):
        if self.is_busy():return
        if not self.report:messagebox.showinfo("Remember correction","Attach the matching artwork first.",parent=self.root);return
        note=simpledialog.askstring("Remember artistic correction","Write YOUR reusable correction. This saves a lesson, not model weights.",initialvalue=self.latest[:1200],parent=self.root)
        if note is None:return
        try:memory.save_lesson(self.db,self.report,note);self.status.set("Artist correction saved to the existing shared lesson database.")
        except Exception as exc:messagebox.showerror("Remember artistic correction",str(exc),parent=self.root)
    def feedback(self):
        if self.is_busy() or not self.report:return
        selection=simpledialog.askstring("Record feedback","Choose one issue: "+", ".join(sorted(engine.ISSUES)),parent=self.root)
        if selection is None:return
        note=simpledialog.askstring("Record feedback","Optional note from you:",parent=self.root)
        if note is None:return
        try:memory.remember(self.db,self.report,selection.strip(),note);self.status.set("Feedback recorded.")
        except Exception as exc:messagebox.showerror("Feedback",str(exc),parent=self.root)
    def show_lessons(self):
        if self.is_busy():return
        w=tk.Toplevel(self.root);w.title("Artistic memory");w.geometry("680x530")
        style=tk.StringVar(value="Icon");ttk.Combobox(w,textvariable=style,values=list(STYLES),state="readonly").pack(fill="x",padx=10,pady=6)
        text=tk.Text(w,wrap="word");text.pack(fill="both",expand=True,padx=10)
        def refresh(*_):
            rows=memory.lessons(self.db,STYLES[style.get()])
            text.configure(state="normal");text.delete("1.0","end")
            for r in rows:text.insert("end",str(r["id"])+" · "+r["note"]+"\n\n")
            text.configure(state="disabled")
        def forget():
            i=simpledialog.askinteger("Forget correction","Lesson ID:",parent=w,minvalue=1)
            if i and messagebox.askyesno("Forget correction","Delete the selected artist-approved lesson?",parent=w):
                memory.forget_lesson(self.db,STYLES[style.get()],i);refresh()
        ttk.Button(w,text="Forget selected lesson by ID",command=forget).pack(pady=6)
        style.trace_add("write",refresh);refresh()
