"""Additive Bonbon/Green Room panel; inherit existing ttk theme, no main UI replacement."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
from pathlib import Path
import threading,queue,json,time
from . import orchestration as core
from . import orchestration_registry as reg

class Panel:
    def __init__(self,root,backstage,brain,is_busy,set_busy):
        self.root=root;self.backstage=backstage;self.brain=brain;self.is_busy=is_busy;self.set_busy=set_busy
        self.journal=core.Journal(backstage);self.active=False;self.probing=False;self.snap=None;self.files=set();self.plan=None;self.cancel=threading.Event();self.events=queue.Queue()
        self.window=w=tk.Toplevel(root);w.title("Alphonse · The Art of Orchestration 3.0")
        w.geometry(f"{min(1150,w.winfo_screenwidth()-50)}x{min(800,w.winfo_screenheight()-100)}");w.minsize(620,470)
        outer=ttk.Frame(w,padding=10);outer.pack(fill="both",expand=True)
        ttk.Label(outer,text="The Art of Orchestration",font=("Georgia",21,"bold")).pack(anchor="w")
        top=ttk.Frame(outer);top.pack(fill="x",pady=6)
        self.location=tk.StringVar(value="Local")
        ttk.Label(top,text="Inference endpoint").pack(side="left")
        loc=ttk.Combobox(top,textvariable=self.location,values=tuple(core.PORTS),state="readonly",width=12);loc.pack(side="left",padx=6);loc.bind("<<ComboboxSelected>>",self.invalidate)
        self.refresh_btn=ttk.Button(top,text="Refresh availability",command=self.refresh);self.refresh_btn.pack(side="left")
        from . import perception_ui
        ttk.Button(top,text="Perception",command=lambda:perception_ui.open_panel(root,backstage,brain,is_busy,set_busy)).pack(side="left",padx=5)
        self.status=tk.StringVar(value="Not checked · no inference started")
        ttk.Label(outer,textvariable=self.status,wraplength=900).pack(fill="x",pady=(0,5))
        self.tabs=ttk.Notebook(outer);self.tabs.pack(fill="both",expand=True)
        cast=ttk.Frame(self.tabs,padding=8);delegate=ttk.Frame(self.tabs,padding=8);journal=ttk.Frame(self.tabs,padding=8);gpu=ttk.Frame(self.tabs,padding=8)
        for frame,label in ((cast,"Casting Director"),(delegate,"Delegation / Roundtable"),(journal,"Director’s Journal"),(gpu,"Resources")):self.tabs.add(frame,text=label)
        self.delegate=delegate
        pathline=ttk.Frame(cast);pathline.pack(fill="x")
        self.stage=tk.StringVar(value=str(reg.DEFAULT_STAGE))
        ttk.Label(pathline,text="Staging folder").pack(side="left")
        ttk.Entry(pathline,textvariable=self.stage).pack(side="left",fill="x",expand=True,padx=5)
        ttk.Button(pathline,text="Browse",command=self.pick_folder).pack(side="left")
        tableframe=ttk.Frame(cast);tableframe.pack(fill="both",expand=True,pady=6)
        self.casting=ttk.Treeview(tableframe,columns=("role","state","files"),show="tree headings",selectmode="browse")
        self.casting.heading("#0",text="Model");self.casting.column("#0",width=245,minwidth=150)
        for key,label,width in (("role","Role",200),("state","Runtime state",275),("files","Staged checkpoint(s)",240)):
            self.casting.heading(key,text=label);self.casting.column(key,width=width,minwidth=100)
        vs=ttk.Scrollbar(tableframe,orient="vertical",command=self.casting.yview);hs=ttk.Scrollbar(tableframe,orient="horizontal",command=self.casting.xview);self.casting.configure(yscrollcommand=vs.set,xscrollcommand=hs.set)
        self.casting.grid(row=0,column=0,sticky="nsew");vs.grid(row=0,column=1,sticky="ns");hs.grid(row=1,column=0,sticky="ew")
        tableframe.rowconfigure(0,weight=1);tableframe.columnconfigure(0,weight=1)
        self.details=self.textbox(cast,5,readonly=True)
        self.casting.bind("<<TreeviewSelect>>",self.cast_detail)
        # Delegation form is intentionally split into a scrollable form and persistent current-plan preview.
        split=ttk.Panedwindow(delegate,orient="vertical");split.pack(fill="both",expand=True)
        pane=ttk.Frame(split);preview=ttk.Frame(split);split.add(pane,weight=3);split.add(preview,weight=2)
        canvas=tk.Canvas(pane,highlightthickness=0,bg=root.cget("bg"));scroll=ttk.Scrollbar(pane,orient="vertical",command=canvas.yview)
        scroll.pack(side="right",fill="y");canvas.pack(side="left",fill="both",expand=True);canvas.configure(yscrollcommand=scroll.set)
        form=ttk.Frame(canvas,padding=4);item=canvas.create_window(0,0,anchor="nw",window=form)
        form.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(item,width=e.width))
        self.task=tk.StringVar(value="Roundtable critique")
        ttk.Label(form,text="Assignment type").pack(anchor="w")
        ttk.Combobox(form,textvariable=self.task,values=core.TASKS,state="readonly").pack(fill="x")
        self.task.trace_add("write",lambda *_:self.invalidate_plan())
        ttk.Label(form,text="Artist instructions (up to 4,800 characters)").pack(anchor="w",pady=(6,1))
        self.prompt=self.textbox(form,5);self.prompt.insert("1.0","Compare source and candidate. Identify source-supported discrepancies and propose engraving-safe corrections.")
        self.paths=[tk.StringVar(),tk.StringVar()]
        for n,label in enumerate(("Source / reference","Candidate / proof")):
            row=ttk.Frame(form);row.pack(fill="x",pady=3);ttk.Label(row,text=label,width=20).pack(side="left")
            ttk.Entry(row,textvariable=self.paths[n]).pack(side="left",fill="x",expand=True)
            ttk.Button(row,text="Choose",command=lambda n=n:self.pick(n)).pack(side="left",padx=4)
            ttk.Button(row,text="Clear",command=lambda n=n:self.paths[n].set("")).pack(side="left")
        ttk.Label(form,text="Available execution adapters · select one specialist or 2–3 independent critics").pack(anchor="w",pady=(6,1))
        listframe=ttk.Frame(form);listframe.pack(fill="x")
        self.models=tk.Listbox(listframe,height=5,selectmode="extended",exportselection=False)
        sb=ttk.Scrollbar(listframe,command=self.models.yview);self.models.config(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y");self.models.pack(fill="x",expand=True)
        self.cast_ids=[]
        r=ttk.Frame(form);r.pack(fill="x",pady=4);ttk.Label(r,text="Optional independent chair").pack(side="left")
        self.chair=tk.StringVar(value="None")
        self.chairbox=ttk.Combobox(r,textvariable=self.chair,state="readonly",values=("None",));self.chairbox.pack(side="left",fill="x",expand=True,padx=5)
        ttk.Button(r,text="Recommend cast",command=self.suggest).pack(side="left")
        ttk.Button(form,text="Preview delegation plan",command=self.preview_plan).pack(fill="x",pady=4)
        self.plan_text=self.textbox(preview,7,readonly=True)
        controls=ttk.Frame(delegate);controls.pack(fill="x",pady=(4,0))
        self.runbtn=ttk.Button(controls,text="Approve & run exact plan",style="Accent.TButton",command=self.run,state="disabled");self.runbtn.pack(side="left")
        self.stopbtn=ttk.Button(controls,text="Stop after current operation",command=self.stop,state="disabled");self.stopbtn.pack(side="left",padx=5)
        ttk.Label(controls,text="RunPod must already be connected.").pack(side="left")
        for p in self.paths:p.trace_add("write",lambda *_:self.invalidate_plan())
        self.chair.trace_add("write",lambda *_:self.invalidate_plan())
        self.models.bind("<<ListboxSelect>>",lambda _:self.invalidate_plan())
        self.prompt.bind("<<Modified>>",self.prompt_modified)
        # Journal history, exact raw replies, artist decision and note.
        jr=ttk.Frame(journal);jr.pack(fill="x")
        ttk.Button(jr,text="Refresh journal",command=self.load_journal).pack(side="left")
        self.history=ttk.Treeview(journal,columns=("task","state","decision"),show="tree headings",height=7)
        self.history.heading("#0",text="Run");self.history.column("#0",width=170)
        for k in ("task","state","decision"):self.history.heading(k,text=k.title());self.history.column(k,width=145)
        self.history.pack(fill="x",pady=4);self.history.bind("<<TreeviewSelect>>",self.show_journal)
        self.journal_text=self.textbox(journal,10,readonly=True)
        self.review_note=tk.StringVar()
        ttk.Entry(journal,textvariable=self.review_note).pack(fill="x",pady=4)
        rr=ttk.Frame(journal);rr.pack(fill="x")
        for label,d in (("Approve notes","approved"),("Reject","rejected"),("Needs revision","revise")):ttk.Button(rr,text=label,command=lambda d=d:self.decide(d)).pack(side="left",padx=2)
        ttk.Button(rr,text="Delete record",command=self.delete).pack(side="left",padx=2)
        ttk.Button(rr,text="Mark interrupted",command=self.recover).pack(side="left",padx=2)
        self.resources=self.textbox(gpu,15,readonly=True)
        self.put(self.resources,"Refresh availability to inspect existing services. No GPU is started, stopped, unloaded or restarted. Local nvidia-smi is advisory; remote resources are not inferred from it.")
        self.populate();self.load_journal();w.protocol("WM_DELETE_WINDOW",self.close);w.after(100,self.poll)
    def textbox(self,parent,height,readonly=False):
        f=ttk.Frame(parent);f.pack(fill="both",expand=True)
        style=ttk.Style(self.root)
        t=tk.Text(f,height=height,wrap="word",font=("Segoe UI",10),bg=style.lookup("Treeview","background") or "#ffffff",fg=style.lookup("Treeview","foreground") or "#151515",insertbackground=style.lookup("Treeview","foreground") or "#151515")
        sb=ttk.Scrollbar(f,command=t.yview);sb.pack(side="right",fill="y");t.config(yscrollcommand=sb.set);t.pack(fill="both",expand=True)
        if readonly:t.configure(state="disabled")
        return t
    def put(self,t,s):
        t.configure(state="normal");t.delete("1.0","end");t.insert("1.0",s);t.configure(state="disabled")
    def invalidate(self,*_):
        self.snap=None;self.invalidate_plan();self.populate();self.status.set("Endpoint changed · refresh before planning.")
    def invalidate_plan(self,*_):
        if self.active:return
        self.plan=None;self.runbtn.config(state="disabled")
    def prompt_modified(self,_):
        if self.prompt.edit_modified():
            self.prompt.edit_modified(False);self.invalidate_plan()
    def pick_folder(self):
        v=filedialog.askdirectory(parent=self.window)
        if v:self.stage.set(v);self.refresh()
    def pick(self,n):
        v=filedialog.askopenfilename(parent=self.window,filetypes=[("Images","*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff"),("All files","*")])
        if v:self.paths[n].set(v)
    def refresh(self):
        if self.active or self.probing:return
        self.invalidate_plan();self.probing=True;self.refresh_btn.config(state="disabled");self.status.set("Checking loopback APIs and staging files…")
        location=self.location.get();stage=self.stage.get()
        def worker():
            try:self.events.put(("probe",(location,stage,core.snapshot(location),reg.inventory(stage))))
            except Exception as e:self.events.put(("probe_error",str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def populate(self):
        for r in self.casting.get_children():self.casting.delete(r)
        snap=self.snap
        for m in reg.MODELS:
            st=core.state(m,snap,self.files) if snap else "Not checked"
            self.casting.insert("","end",iid=m.id,text=m.name,values=(m.role,st,reg.stage_status(m,self.files)))
        for i,(label,asset) in enumerate(reg.SUPPORT):
            self.casting.insert("","end",iid="asset"+str(i),text=label,values=("Supporting checkpoint","Not standalone","Present (unverified)" if asset in self.files else "Not found"))
        self.models.delete(0,"end");self.cast_ids=[]
        if snap:
            for m in reg.MODELS:
                tag=core.tag_for(m,snap)
                if m.adapter=="ollama" and tag and not snap["error"]:
                    self.cast_ids.append(m.id);self.models.insert("end",m.name+" · "+tag)
        self.chairbox.config(values=("None",*self.cast_ids));self.chair.set("None")
    def cast_detail(self,_=None):
        selection=self.casting.selection()
        if not selection:return
        id=selection[0]
        if id.startswith("asset"):
            label,asset=reg.SUPPORT[int(id[5:])];self.put(self.details,label+"\n"+asset+"\nSupporting file only.");return
        m=reg.BY_ID[id]
        self.put(self.details,f"{m.name}\nCapabilities: {', '.join(m.capabilities)}\nHistory: {m.origin} (not live verification)\nAdapter: {m.adapter}\n{m.notes}\nRequired files: "+", ".join(m.assets))
    def suggest(self):
        if self.active:return
        self.models.selection_clear(0,"end")
        rec=core.recommendations(self.task.get())
        options=[self.cast_ids.index(i) for i in rec if i in self.cast_ids]
        for i in options[:2 if self.task.get()=="Roundtable critique" else 1]:self.models.selection_set(i)
        self.status.set("Recommended cast selected. Preview to check exact plan.")
        self.invalidate_plan()
    def preview_plan(self):
        if self.active:return
        try:
            if not self.snap or self.snap["location"]!=self.location.get():raise ValueError("Refresh the selected endpoint first")
            paths=[x.get().strip() for x in self.paths]
            if paths[1] and not paths[0]:raise ValueError("Select source before candidate")
            ev=tuple(core.prepare_image(p) for p in paths if p)
            self.plan=core.propose(self.task.get(),self.prompt.get("1.0","end-1c"),self.location.get(),[self.cast_ids[i] for i in self.models.curselection()],self.snap,ev,None if self.chair.get()=="None" else self.chair.get())
            self.put(self.plan_text,json.dumps(self.plan.public(),ensure_ascii=False,indent=2)+"\n\n"+core.specialist_plan(self.plan.task))
            self.runbtn.config(state="normal");self.status.set("Preview ready · no inference yet.")
        except Exception as e:messagebox.showerror("Plan",str(e),parent=self.window)
    def run(self):
        if not self.plan or self.active or self.is_busy():return messagebox.showinfo("Wait","Preview a plan, then finish any active Green Room task.",parent=self.window)
        plan=self.plan
        chair=None if self.chair.get()=="None" else self.chair.get()
        if (plan.task!=self.task.get() or plan.location!=self.location.get() or plan.prompt!=self.prompt.get("1.0","end-1c").strip() or tuple(i for i,_ in plan.models)!=tuple(self.cast_ids[i] for i in self.models.curselection()) or chair!=(plan.chair[0] if plan.chair else None)):
            self.invalidate_plan();return messagebox.showinfo("Plan changed","Preview the changed instructions before approval.",parent=self.window)
        desc=f"Run {len(plan.models)+(1 if plan.chair else 0)} sequential model request(s) on {plan.location}?\n\n"+", ".join(t for _,t in plan.models)+("\nChair: "+plan.chair[1] if plan.chair else "")+f"\n\n{len(plan.evidence)} prepared image(s) and instructions will be sent to the selected API. Prompts, hashes and replies are saved locally in the Director's Journal. No artwork is modified."
        if plan.location=="RunPod":desc+="\n\nThis uses an already-running paid GPU through the SSH tunnel; billing continues until you stop the pod in RunPod. No pod will be started or stopped."
        if not messagebox.askyesno("Approve exact delegation",desc,parent=self.window):return
        self.active=True;self.cancel.clear();self.set_busy(True);self.runbtn.config(state="disabled");self.stopbtn.config(state="normal");self.refresh_btn.config(state="disabled")
        approved=plan.digest();self.status.set("Running approved plan…")
        def worker():
            try:self.events.put(("done",core.execute(plan,approved,self.journal,self.brain,self.backstage,self.cancel,lambda m:self.events.put(("progress",m)))))
            except Exception as e:self.events.put(("error",str(e)))
        threading.Thread(target=worker,daemon=False).start()
    def stop(self):
        self.cancel.set();self.stopbtn.config(state="disabled");self.status.set("Cancellation requested · no new calls. In-flight server work may continue.")
    def poll(self):
        if not self.window.winfo_exists():return
        while True:
            try:kind,value=self.events.get_nowait()
            except queue.Empty:break
            if kind in ("probe","probe_error"):
                self.probing=False;self.refresh_btn.config(state="normal")
                if kind=="probe_error":self.status.set(value);continue
                location,stage,snap,files=value
                if location!=self.location.get() or stage!=self.stage.get():continue
                self.snap=snap;self.files=files;self.populate()
                self.status.set("API "+("unreachable: "+snap["error"] if snap["error"] else "responded · "+str(len(snap["models"]))+" registered tags."))
                self.put(self.resources,json.dumps({k:v for k,v in snap.items() if k!="comfy_files"},indent=2,ensure_ascii=False)+"\n\nComfy port 8188 may be local or an established tunnel. No global GPU allocation guarantee; sequential shared job guard only.")
            elif kind=="progress":self.status.set(value)
            else:
                self.active=False;self.set_busy(False);self.stopbtn.config(state="disabled");self.refresh_btn.config(state="normal");self.invalidate_plan();self.load_journal()
                if kind=="done":
                    self.history.selection_set(value);self.show_journal();self.tabs.select(2);self.status.set("Run recorded · inspect each result and review status.")
                else:self.status.set("Error: "+value)
        self.window.after(120,self.poll)
    def load_journal(self):
        for r in self.history.get_children():self.history.delete(r)
        for r in self.journal.list():
            plan=json.loads(r["plan"]);self.history.insert("","end",iid=r["id"],text=r["id"][:12],values=(plan["task"],r["state"],r["decision"]))
    def selected(self):
        sel=self.history.selection();return sel[0] if sel else None
    def show_journal(self,_=None):
        i=self.selected()
        if not i:return
        d=self.journal.detail(i);r=d["run"];self.review_note.set(r["note"])
        out=f"State: {r['state']} · review: {r['decision']}\n\nPLAN\n"+json.dumps(json.loads(r["plan"]),indent=2,ensure_ascii=False)
        for a in d["attempts"]:
            out+=f"\n\n{a['role']} · {a['model']} · {a['state']}\n"+(a["output"] or a["error"] or "No returned result.")+"\nMetrics: "+(a["metrics"] or "{}")
        out+="\n\nEVENTS\n"+"\n".join(e["text"] for e in d["events"])
        self.put(self.journal_text,out)
    def decide(self,d):
        if self.active or not self.selected():return
        try:
            if messagebox.askyesno("Review journal notes","Record this review decision? This does not alter artwork, model weights or memory.",parent=self.window):
                i=self.selected();self.journal.decide(i,d,self.review_note.get());self.load_journal();self.history.selection_set(i);self.show_journal()
        except Exception as e:messagebox.showerror("Review",str(e),parent=self.window)
    def delete(self):
        if self.active or not self.selected():return
        try:
            if messagebox.askyesno("Delete record","Permanently delete the selected journal record?",parent=self.window):self.journal.delete(self.selected());self.load_journal();self.put(self.journal_text,"")
        except Exception as e:messagebox.showerror("Delete",str(e),parent=self.window)
    def recover(self):
        if self.active or self.is_busy() or not self.selected():return
        try:
            if messagebox.askyesno("Mark interrupted","Only do this if the original worker has stopped. This marks records failed; it does not cancel server tasks.",parent=self.window):self.journal.recover(self.selected());self.load_journal()
        except Exception as e:messagebox.showerror("Recover",str(e),parent=self.window)
    def close(self):
        if self.active:self.stop();return
        self.window.destroy()

def open_panel(root,backstage,brain,is_busy,set_busy):
    current=getattr(root,"_alphonse_orchestration",None)
    if current and current.window.winfo_exists():current.window.lift();return current
    panel=Panel(root,backstage,brain,is_busy,set_busy);root._alphonse_orchestration=panel;return panel
