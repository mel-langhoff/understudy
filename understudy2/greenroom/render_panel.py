"""Single render accessory for the existing Green Room transcript."""
from pathlib import Path
import queue, threading, tkinter as tk
from tkinter import ttk, filedialog, messagebox
from .render_bridge import core
from .artistic_intelligence import engine, memory
from .artistic_intelligence.gui import IMAGE_TYPES

class RenderPanel:
    def __init__(self,root,backstage,art,is_busy,sync_busy,status,append):
        self.root=root;self.backstage=Path(backstage);self.art=art;self.is_busy=is_busy;self.sync_busy=sync_busy
        self.status=status;self.append=append;self.win=None;self.events=queue.Queue();self.running=False
        self.folder=None;self.auto_id=None;self.root.after(150,self.drain)
    def open(self,draft=None):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify();self.win.lift()
            if self.art.paths and not self.running:
                self.proof=self.art.paths.get("proof")
                self.raw.set(str(self.art.paths.get("raw","")))
                self.source.set(str(self.art.paths.get("source","")))
                self.find_base()
            if draft is not None and not self.running:self.notes.delete("1.0","end");self.notes.insert("1.0",draft)
            return
        w=tk.Toplevel(self.root);self.win=w;w.title("Green Room · Generate stencil");w.geometry("800x720");w.minsize(680,640);w.transient(self.root);w.protocol("WM_DELETE_WINDOW",w.withdraw)
        box=ttk.Frame(w,padding=12);box.pack(fill="both",expand=True)
        self.mode=tk.StringVar(value="Cloud worker")
        paths=self.art.paths or {}
        self.source=tk.StringVar(value=str(paths.get("source","")));self.raw=tk.StringVar(value=str(paths.get("raw","")))
        self.proof=paths.get("proof");self.base=None
        self.matched=tk.BooleanVar(value=False)
        self.threshold=tk.StringVar(value="128")
        self.localroot=tk.StringVar(value=str(Path.home()/"Documents/coding_projects/ComfyUI_windows_portable/ComfyUI"))
        self.port=tk.StringVar(value="8188")
        self.settings={k:tk.StringVar(value=str(v)) for k,v in core.DEFAULT.items()}
        self.msg=tk.StringVar(value="Choose source, engine and instructions.")
        ttk.Label(box,text="Create one Icon candidate",font=("Segoe UI",15,"bold")).pack(anchor="w")
        row=ttk.Frame(box);row.pack(fill="x",pady=5)
        ttk.Label(row,text="Processing").pack(side="left")
        selector=ttk.Combobox(row,textvariable=self.mode,values=("Cloud worker","Local ComfyUI","CPU proof only"),state="readonly",width=22);selector.pack(side="left",padx=6)
        def path_field(label,var,directory=False):
            row=ttk.Frame(box);row.pack(fill="x",pady=3)
            ttk.Label(row,text=label,width=16).pack(side="left")
            e=ttk.Entry(row,textvariable=var);e.pack(side="left",fill="x",expand=True)
            def pick():
                if self.running:return
                v=filedialog.askdirectory(parent=w) if directory else filedialog.askopenfilename(parent=w,filetypes=IMAGE_TYPES)
                if v:var.set(v)
            ttk.Button(row,text="Browse",command=pick).pack(side="right",padx=4)
            return row
        path_field("Source photo",self.source)
        path_field("Raw artwork",self.raw)
        ttk.Checkbutton(box,text="Matched baseline: keep source, init, seed, LoRA, CFG, denoise and steps; add instructions only",variable=self.matched,command=self.toggle_matched).pack(anchor="w")
        self.base_label=tk.StringVar(value="")
        ttk.Label(box,textvariable=self.base_label,wraplength=720).pack(anchor="w",pady=2)
        ttk.Label(box,text="Artist instructions (Alphonse's draft is editable)").pack(anchor="w",pady=(5,0))
        self.notes=tk.Text(box,height=5,wrap="word");self.notes.pack(fill="x",pady=3)
        if draft:self.notes.insert("1.0",draft)
        controls=ttk.Frame(box);controls.pack(fill="x",pady=4)
        self.control_entries=[]
        for i,(k,v) in enumerate(self.settings.items()):
            cell=ttk.Frame(controls);cell.grid(row=i//3,column=i%3,sticky="ew",padx=3)
            controls.columnconfigure(i%3,weight=1)
            ttk.Label(cell,text=k.title()).pack(anchor="w")
            e=ttk.Entry(cell,textvariable=v,width=10);e.pack(fill="x");self.control_entries.append(e)
        r=ttk.Frame(box);r.pack(fill="x",pady=3)
        ttk.Label(r,text="Proof threshold (1–254)").pack(side="left")
        ttk.Entry(r,textvariable=self.threshold,width=8).pack(side="left",padx=8)
        ttk.Label(r,text="Lower threshold = fewer black pixels").pack(side="left")
        self.local_fields=path_field("Local ComfyUI",self.localroot,True)
        self.portrow=ttk.Frame(box);self.portrow.pack(fill="x",pady=3)
        ttk.Label(self.portrow,text="Loopback port").pack(side="left")
        ttk.Combobox(self.portrow,textvariable=self.port,values=("8188","8189"),state="readonly",width=8).pack(side="left",padx=5)
        self.go=ttk.Button(box,text="Approve and generate",command=self.submit);self.go.pack(anchor="w",pady=5)
        self.bar=ttk.Progressbar(box,mode="determinate",maximum=100);self.bar.pack(fill="x",pady=4)
        ttk.Label(box,textvariable=self.msg,wraplength=720).pack(anchor="w",pady=4)
        r=ttk.Frame(box);r.pack(fill="x")
        ttk.Button(r,text="Refresh job",command=self.refresh).pack(side="left",padx=2)
        ttk.Button(r,text="Attach result to chat",command=self.attach_result).pack(side="left",padx=2)
        ttk.Button(r,text="Open result folder",command=self.open_folder).pack(side="left",padx=2)
        ttk.Button(r,text="Choose previous job",command=self.select_job).pack(side="left",padx=2)
        ttk.Button(box,text="Resolve uncertain job manually…",command=self.resolve).pack(anchor="w",pady=3)
        self.source.trace_add("write",lambda *_:self.find_base())
        self.mode.trace_add("write",lambda *_:self.mode_changed())
        self.find_base();self.mode_changed()
        if self.folder is None:
            try:
                rows=core.jobs(self.backstage)
                if rows:self.folder=rows[0][0];self.display(core.receipt(self.folder))
            except Exception as e:self.msg.set(str(e))
        else:self.display(core.receipt(self.folder))
    def find_base(self):
        try:self.base=core.baseline(self.source.get(),self.proof) if self.source.get() and self.proof else None
        except Exception:self.base=None
        self.matched.set(bool(self.base))
        self.base_label.set("Matched input verified: "+str(self.base["folder"].name) if self.base else "Fresh candidate: exact baseline graph unavailable. Not a controlled A/B test.")
        self.toggle_matched()
    def toggle_matched(self):
        use=self.matched.get() and self.base is not None
        if self.matched.get() and not self.base:self.matched.set(False)
        if use:
            for k,v in self.base["settings"].items():self.settings[k].set(str(v))
        for e in self.control_entries:e.configure(state="disabled" if use else "normal")
    def mode_changed(self):
        local=self.mode.get()=="Local ComfyUI"
        for frame in (self.local_fields,self.portrow):
            # Hide the local path controls for cloud/proof. Restore before submit button.
            if local:frame.pack(fill="x",pady=3,before=self.go)
            else:frame.pack_forget()
        self.go.configure(text="Approve proof correction" if self.mode.get()=="CPU proof only" else "Approve and generate")
    def submit(self):
        if self.running or self.is_busy():return
        mode={"Cloud worker":"cloud","Local ComfyUI":"local","CPU proof only":"proof"}[self.mode.get()]
        source=self.source.get();raw=self.raw.get() or None;notes=self.notes.get("1.0","end-1c").strip()
        base=self.base if self.matched.get() and mode!="proof" else None
        try:
            threshold=int(self.threshold.get())
            settings={k:(int(v.get()) if k in ("edge","seed","steps") else float(v.get())) for k,v in self.settings.items()}
            localroot=self.localroot.get();port=int(self.port.get())
            if mode!="proof" and not base and core.active(self.backstage):raise RuntimeError("Previous render unresolved. Refresh its status first.")
            if mode=="local" and not (Path(localroot)/"main.py").is_file():raise ValueError("Choose the actual local ComfyUI folder.")
        except Exception as e:messagebox.showerror("Check render settings",str(e),parent=self.win);return
        target={"cloud":"Private Drive; existing worker may use paid GPU. This does not start a Pod.","local":"Existing local ComfyUI; no Pod. Required model files and nodes must be installed.","proof":"CPU-only proof; no FLUX generation, raw stays identical."}[mode]
        brief=("Matched generation baseline; prompt only. Proof threshold is separate; match the previous threshold for a fair comparison." if base else "Fresh candidate with displayed settings.") if mode!="proof" else f"New threshold {threshold}."
        if not messagebox.askyesno("Approve one candidate",target+"\n\n"+brief+"\n\nPrevious artwork stays unchanged. Continue?",parent=self.win):return
        self.msg.set("Preparing one approved candidate…");self.bar.configure(mode="indeterminate");self.bar.start(20)
        def task():
            f=core.prepare(self.backstage,source,notes,threshold,mode,settings,base,raw)
            self.events.put(("folder",f))
            if mode=="cloud":core.publish(f,emit=lambda t:self.events.put(("status",t)))
            elif mode=="local":core.local(f,localroot,port,emit=lambda t:self.events.put(("status",t)))
            return f
        self.start(task)
    def start(self,fn):
        self.running=True;self.sync_busy(True);self.go.configure(state="disabled")
        def work():
            try:self.events.put(("done",fn()))
            except Exception as e:self.events.put(("error",str(e)))
        threading.Thread(target=work,daemon=False).start()
    def refresh(self):
        if self.running or self.is_busy() or self.folder is None:return
        if core.receipt(self.folder).get("mode")!="cloud":
            self.display(core.receipt(self.folder));return
        f=self.folder
        self.msg.set("Checking the recorded job ID…")
        self.start(lambda:(core.refresh(f),f)[1])
    def drain(self):
        try:
            while True:
                kind,value=self.events.get_nowait()
                if kind=="folder":self.folder=value
                elif kind=="status":self.msg.set(value);self.status.set(value)
                else:
                    self.running=False;self.sync_busy(False)
                    self.go.configure(state="normal");self.bar.stop()
                    if kind=="error":
                        self.bar.configure(mode="determinate",value=0);self.msg.set("Not verified · "+value);self.status.set("Render not verified. Inspect job before retrying.")
                    elif kind=="done":
                        self.folder=value;r=core.receipt(value);self.display(r)
                        if r.get("state")=="done":self.status.set("Stencil candidate ready · Open Generate stencil → Attach result to chat.")
        except queue.Empty:pass
        finally:self.root.after(150,self.drain)
    def display(self,r):
        st=r.get("state","unknown")
        if self.auto_id is not None:self.root.after_cancel(self.auto_id);self.auto_id=None
        self.bar.stop();self.bar.configure(mode="determinate")
        self.bar["value"]={"prepared":5,"publishing":10,"queued":15,"validating":30,"rendering":50,"uploading":85,"done":100}.get(st,0)
        self.msg.set(st.upper()+" · "+self.folder.name+(" · "+str(r.get("error")) if r.get("error") else ""))
        self.status.set("Stencil job: "+st)
        if r.get("mode")=="cloud" and st in ("queued","validating","rendering","uploading"):
            self.auto_id=self.root.after(10000,self.auto_refresh)
    def auto_refresh(self):
        self.auto_id=None
        if self.running or self.is_busy():
            self.auto_id=self.root.after(10000,self.auto_refresh);return
        self.refresh()
    def select_job(self):
        if self.running:return
        v=filedialog.askdirectory(parent=self.win,initialdir=core.job_root(self.backstage),title="Choose previous Green Room job")
        if not v:return
        f=Path(v).resolve()
        if f.parent!=core.job_root(self.backstage).resolve() or not (f/"receipt.json").is_file():
            messagebox.showerror("Job folder","Choose a Green Room render job folder.",parent=self.win);return
        self.folder=f;self.display(core.receipt(f))
    def open_folder(self):
        if self.folder is None:return
        import os
        os.startfile(str(self.folder))
    def attach_result(self):
        if self.running or self.is_busy() or self.folder is None:return
        f=self.folder
        if core.receipt(f).get("state")!="done" or not all((f/n).is_file() for n in ("source.png","raw.png","proof.png")):
            messagebox.showinfo("Result not ready","Wait for a verified completed result.",parent=self.win);return
        self.art.clear()
        try:
            self.art.paths={"source":f/"source.png","raw":f/"raw.png","proof":f/"proof.png"}
            self.art.report=engine.assess(f/"source.png",f/"proof.png",style="icon",preferences=memory.counts(self.art.db,"icon"))
            self.art.report["raw_sha256"]=engine.digest(f/"raw.png");self.art.label.set("New stencil candidate attached · raw included")
            self.status.set("Candidate attached. Ask Al to critique his own work.")
            self.append("Status","Attached completed candidate "+f.name+". Raw and proof are available for visual review.")
            self.win.withdraw();self.art.attach()
        except Exception as e:self.art.clear();messagebox.showerror("Attach candidate",str(e),parent=self.win)
    def resolve(self):
        if self.running or self.is_busy() or self.folder is None:return
        if messagebox.askyesno("Resolve job","Only after manually checking RunPod/ComfyUI, mark this unresolved job closed? This does not cancel an active or queued render. Never use to bypass an active job.",parent=self.win):
            core.abandon(self.folder);self.display(core.receipt(self.folder))
