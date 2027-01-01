"""Additive Green Room Perception window. Existing themes and original evidence remain unchanged."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
from pathlib import Path
import json,sys,threading,queue
from . import perception as core
from . import orchestration as orch

class Panel:
    def __init__(self,root,backstage,brain,is_busy,set_busy):
        self.root=root;self.backstage=backstage;self.brain=brain;self.is_busy=is_busy;self.set_busy=set_busy;self.journal=orch.Journal(backstage)
        self.window=w=tk.Toplevel(root);w.title("Alphonse · The Art of Perception");w.geometry("1050x720");w.minsize(690,530)
        self.active=False;self.cancel=threading.Event();self.events=queue.Queue();self.plan=None;self.run_id=None;self.picture=None
        frame=ttk.Frame(w,padding=10);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="The Art of Perception",font=("Georgia",20,"bold")).pack(anchor="w")
        self.status=tk.StringVar(value="Prepare and approve an inspection. No model started.")
        ttk.Label(frame,textvariable=self.status,wraplength=900).pack(fill="x",pady=4)
        split=ttk.Panedwindow(frame,orient="horizontal");split.pack(fill="both",expand=True)
        # PERCEPTION_SCROLL_FIX_V2
        sidebar = ttk.Frame(split, padding=6)
        review = ttk.Frame(split, padding=6)
        split.add(sidebar, weight=1)
        split.add(review, weight=2)
        actions = ttk.Frame(sidebar)
        actions.pack(side="bottom", fill="x", pady=5)
        viewport = ttk.Frame(sidebar)
        viewport.pack(fill="both", expand=True)
        bg = ttk.Style(w).lookup("TFrame", "background") or "#FFF8EB"
        scroll_canvas = tk.Canvas(viewport, highlightthickness=0, bg=bg)
        scrollbar = ttk.Scrollbar(viewport, orient="vertical", command=scroll_canvas.yview)
        scrollbar.pack(side="right", fill="y")
        scroll_canvas.pack(side="left", fill="both", expand=True)
        scroll_canvas.configure(yscrollcommand=scrollbar.set)
        panel = ttk.Frame(scroll_canvas)
        content = scroll_canvas.create_window((0, 0), window=panel, anchor="nw")
        panel.bind("<Configure>", lambda e: scroll_canvas.configure(scrollregion=scroll_canvas.bbox("all")))
        scroll_canvas.bind("<Configure>", lambda e: scroll_canvas.itemconfigure(content, width=e.width))
        def wheel(event):
            if event.delta:
                scroll_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
            return "break"
        def bind_scroll(widget):
            if not isinstance(widget, (tk.Text, ttk.Combobox)):
                widget.bind("<MouseWheel>", wheel, add="+")
            for child in widget.winfo_children():
                bind_scroll(child)
        scroll_canvas.bind("<MouseWheel>", wheel)
        w.after_idle(lambda: bind_scroll(panel))

        self.mode=tk.StringVar(value=core.MODES[0]);self.folder=tk.StringVar(value=str(core.DEFAULT_DIR));self.py=tk.StringVar(value=sys.executable)
        self.task=tk.StringVar(value="Locate named feature");self.query=tk.StringVar(value="light denim jacket")
        self.route=tk.StringVar(value=core.ROUTES[0]);self.tag=tk.StringVar(value=core.ROSTER[0])
        self.paths=[tk.StringVar(),tk.StringVar()]
        def choice(label,var,choices):
            ttk.Label(panel,text=label).pack(anchor="w")
            ttk.Combobox(panel,textvariable=var,values=choices,state="readonly").pack(fill="x",pady=(0,4))
        def field(label,var,browse=None):
            ttk.Label(panel,text=label).pack(anchor="w")
            row=ttk.Frame(panel);row.pack(fill="x",pady=(0,4))
            ttk.Entry(row,textvariable=var).pack(side="left",fill="x",expand=True)
            if browse:ttk.Button(row,text="Browse",command=browse).pack(side="right")
        buttons=ttk.Frame(actions);buttons.pack(fill="x",pady=5)
        ttk.Button(buttons,text="Check availability",command=self.check).pack(side="left",fill="x",expand=True)
        ttk.Button(buttons,text="Preview",command=self.preview).pack(side="left",fill="x",expand=True)
        self.runbtn=ttk.Button(actions,text="Approve & inspect",command=self.run,state="disabled",style="Accent.TButton");self.runbtn.pack(fill="x")
        self.stopbtn=ttk.Button(actions,text="Stop",command=self.stop,state="disabled");self.stopbtn.pack(fill="x",pady=3)
        intervention_row=ttk.Frame(actions);intervention_row.pack(fill="x",pady=3)
        ttk.Button(intervention_row,text="Segment · SAM 2.1",command=self.open_segmentation).pack(side="left",fill="x",expand=True)
        ttk.Button(intervention_row,text="Tonal Intelligence",command=self.open_intervention).pack(side="left",fill="x",expand=True,padx=(3,0))
        choice("Assignment",self.mode,core.MODES)
        field("Source photograph",self.paths[0],lambda:self.pick(self.paths[0]))
        field("Candidate (optional)",self.paths[1],lambda:self.pick(self.paths[1]))
        field("Expansion models folder",self.folder,lambda:self.pick(self.folder,True))
        field("Florence Python",self.py,lambda:self.pick(self.py))
        choice("Florence CPU task",self.task,tuple(core.TASKS))
        field("Feature to locate",self.query)
        choice("Qwen endpoint",self.route,core.ROUTES)
        choice("Exact Qwen alias/tag",self.tag,(*core.ROSTER,"qwen3-vl-8b"))
        ttk.Label(panel,text="Qwen inspection instructions").pack(anchor="w")
        self.prompt=tk.Text(panel,height=4,wrap="word");self.prompt.pack(fill="x")
        self.prompt.insert("1.0","Identify the light jacket, mustache, face, hat and glass. Compare relative tones and shape fidelity if a candidate is provided. Clearly identify uncertainties.")
        tabs=ttk.Notebook(review);tabs.pack(fill="both",expand=True)
        img=ttk.Frame(tabs);txt=ttk.Frame(tabs);tabs.add(img,text="Localization");tabs.add(txt,text="Evidence / journal")
        bar=ttk.Frame(img);bar.pack(fill="x")
        self.which=tk.StringVar(value="source");ttk.Radiobutton(bar,text="Source",variable=self.which,value="source",command=self.draw).pack(side="left")
        ttk.Radiobutton(bar,text="Candidate",variable=self.which,value="candidate",command=self.draw).pack(side="left")
        self.canvas=tk.Canvas(img,bg="#FFFFFF",highlightthickness=1);self.canvas.pack(fill="both",expand=True);self.canvas.bind("<Configure>",lambda _:self.draw())
        self.text=tk.Text(txt,wrap="word",state="disabled");scroll=ttk.Scrollbar(txt,command=self.text.yview);scroll.pack(side="right",fill="y");self.text.configure(yscrollcommand=scroll.set);self.text.pack(fill="both",expand=True)
        self.review_tabs=tabs;self.output=None;self.images=()
        row=ttk.Frame(review);row.pack(fill="x",pady=4)
        for label,decision in (("Approve notes","approved"),("Needs revision","revise"),("Reject","rejected")):
            ttk.Button(row,text=label,command=lambda d=decision:self.review(d)).pack(side="left")
        for var in (self.mode,self.folder,self.py,self.task,self.query,self.route,self.tag,*self.paths):var.trace_add("write",self.invalidate)
        self.prompt.bind("<<Modified>>",self.modified);self.prompt.edit_modified(False)
        w.protocol("WM_DELETE_WINDOW",self.close);w.after(120,self.poll)
    def modified(self,e):
        if self.prompt.edit_modified():self.prompt.edit_modified(False);self.invalidate()
    def invalidate(self,*_):
        if not self.active:self.plan=None;self.runbtn.config(state="disabled")
    def pick(self,var,folder=False):
        p=filedialog.askdirectory(parent=self.window) if folder else filedialog.askopenfilename(parent=self.window)
        if p:var.set(p)
    def put(self,s):
        self.text.configure(state="normal");self.text.delete("1.0","end");self.text.insert("1.0",s);self.text.configure(state="disabled")
    def check(self):
        if self.active:return
        route=self.route.get();tag=self.tag.get();folder=self.folder.get();python=self.py.get()
        self.status.set("Checking files and API metadata (no inference)…")
        def worker():
            p,missing=core.file_state(folder)
            lines=[f"Florence folder: {p}","Named files present (not inference verified)" if not missing else "Missing: "+", ".join(missing)]
            lines.append("Interpreter exists: "+str(Path(python).is_file()))
            free=core.local_mem()
            lines.append(f"Available RAM: {free/1024**3:.1f} GiB" if free is not None else "RAM availability unknown")
            try:lines.append("Qwen advertised capability: "+json.dumps(core.qwen_verify(route,tag),ensure_ascii=False))
            except Exception as e:lines.append("Qwen not verified: "+str(e))
            self.events.put(("check","\n".join(lines)))
        threading.Thread(target=worker,daemon=True).start()
    def preview(self):
        if self.active:return
        try:
            if not self.paths[0].get().strip():raise ValueError("Choose source photograph")
            evidence=tuple(orch.prepare_image(v.get()) for v in self.paths if v.get().strip())
            self.plan=core.propose(self.mode.get(),self.folder.get(),self.py.get(),self.task.get(),self.query.get(),self.route.get(),self.tag.get(),self.prompt.get("1.0","end-1c"),evidence)
            self.images=evidence;self.output=None;self.draw();self.put(json.dumps(self.plan.public(),ensure_ascii=False,indent=2));self.review_tabs.select(1)
            self.runbtn.config(state="normal");self.status.set("Review exact prepared image hashes, routes and instructions. No inference started.")
        except Exception as e:self.invalidate();messagebox.showerror("Preview",str(e),parent=self.window)
    def run(self):
        if not self.plan or self.active or self.is_busy():return
        plan=self.plan
        if plan.prompt!=self.prompt.get("1.0","end-1c").strip():self.invalidate();return
        desc=f"Run {plan.mode} on {len(plan.evidence)} image(s)?\nFlorence runs on local CPU; Qwen uses {plan.route}. Images go only to approved endpoint(s). Results are saved to Director's Journal. No art modified or pods started."
        if plan.mode!="Florence-2" and plan.route.startswith("RunPod"):desc+="\nThis can use paid running compute. No lifecycle action occurs."
        if not messagebox.askyesno("Approve inspection",desc,parent=self.window):return
        self.active=True;self.run_id=None;self.cancel.clear();self.set_busy(True);self.runbtn.config(state="disabled");self.stopbtn.config(state="normal")
        def worker():
            try:self.events.put(("result",core.execute(plan,plan.digest(),self.journal,self.brain,self.backstage,self.cancel,lambda m:self.events.put(("progress",m)))))
            except Exception as e:self.events.put(("error",str(e)))
        threading.Thread(target=worker,daemon=False).start()
    def stop(self):self.cancel.set();self.status.set("Stop requested. Server work may continue until server releases it.");self.stopbtn.config(state="disabled")
    def poll(self):
        while True:
            try:k,v=self.events.get_nowait()
            except queue.Empty:break
            if k=="progress":self.status.set(v[:500])
            elif k=="check":
                if not self.active:self.put(v);self.review_tabs.select(1);self.status.set("Availability check completed.")
            else:
                self.active=False;self.set_busy(False);self.stopbtn.config(state="disabled");self.invalidate()
                if k=="error":self.status.set(v);continue
                self.run_id=v;d=self.journal.detail(v);self.output=None
                lines=[f"Journal: {v}\nStatus: {d['run']['state']}"]
                for a in d["attempts"]:
                    lines.append(f"\n{a['model']} · {a['state']}\n"+(a["output"] or a["error"] or "No result"))
                    if a["model"]=="Florence-2 Large FT" and a["state"]=="done":
                        try:self.output=json.loads(a["output"])
                        except Exception:pass
                self.put("\n".join(lines));self.draw();self.review_tabs.select(0 if self.output else 1);self.status.set("Inspection recorded. Review what was actually returned.")
        if self.window.winfo_exists():self.window.after(120,self.poll)
    def draw(self):
        self.canvas.delete("all");idx=0 if self.which.get()=="source" else 1
        if idx>=len(self.images):return
        from PIL import Image,ImageTk
        from io import BytesIO
        im=Image.open(BytesIO(self.images[idx].data));ow,oh=im.size
        im.thumbnail((max(1,self.canvas.winfo_width()-20),max(1,self.canvas.winfo_height()-20)))
        x=(self.canvas.winfo_width()-im.width)/2;y=(self.canvas.winfo_height()-im.height)/2
        self.picture=ImageTk.PhotoImage(im,master=self.window);self.canvas.create_image(x,y,image=self.picture,anchor="nw")
        if not self.output:return
        res=next((r for r in self.output.get("results",[]) if r.get("role")==self.which.get()),None)
        if not res or res.get("dimensions")!=[ow,oh]:return
        sx=im.width/ow;sy=im.height/oh
        def xy(a):return [x+max(0,min(ow,a[j]))*sx if j%2==0 else y+max(0,min(oh,a[j]))*sy for j in range(len(a))]
        for d in res.get("parsed",{}).values():
            if not isinstance(d,dict):continue
            for i,b in enumerate(d.get("bboxes",[])):
                try:
                    if len(b)!=4:continue
                    box=xy(b);self.canvas.create_rectangle(*box,outline="#C4204C",width=2)
                    labs=d.get("labels",[]);name=str(labs[i])[:60] if i<len(labs) else ""
                    self.canvas.create_text(box[0]+2,box[1]+2,text=name,anchor="nw",fill="#C4204C",font=("Segoe UI",9,"bold"))
                except (TypeError,ValueError,tk.TclError):pass
            for b in d.get("quad_boxes",[]):
                try:
                    if len(b)==8:self.canvas.create_polygon(*xy(b),outline="#8D45B5",fill="",width=2)
                except (ValueError,TypeError,tk.TclError):pass
    def review(self,d):
        if self.active or not self.run_id:return
        if messagebox.askyesno("Review evidence","Record this decision in Director's Journal? It does not alter artwork or memory.",parent=self.window):
            self.journal.decide(self.run_id,d,"Perception review");self.status.set("Artist decision recorded: "+d)
    def open_intervention(self):
        from . import intervention_ui
        intervention_ui.open_panel(self)
    def open_segmentation(self):
        from . import segmentation_ui
        segmentation_ui.open_panel(self)
    def close(self):
        child=getattr(self,"sam_panel",None)
        if child and child.w.winfo_exists() and child.active:child.stop();return
        if self.active:self.stop();return
        self.window.destroy()
def open_panel(root,backstage,brain,is_busy,set_busy):
    p=getattr(root,"_alphonse_perception",None)
    if p and p.window.winfo_exists():p.window.lift();return p
    p=Panel(root,backstage,brain,is_busy,set_busy);root._alphonse_perception=p;return p
