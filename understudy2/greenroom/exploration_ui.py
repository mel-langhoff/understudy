"""Green Room's visual study panel; existing theme and local model coordination."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
from pathlib import Path
from urllib.parse import urlsplit
import queue,threading,time,os,subprocess,sys,re
from . import exploration as ex

class Panel:
    def __init__(self,parent,backstage,brain,get_mode,get_domains,settings,is_busy,set_busy,initial=""):
        self.parent=parent;self.backstage=backstage;self.brain=brain
        self.get_mode=get_mode;self.get_domains=get_domains;self.settings=settings
        self.is_busy=is_busy;self.set_busy=set_busy;self.active=False;self.cancel=threading.Event()
        self.motion=ex.Control(self.cancel);self.events=queue.Queue();self.result=None;self.approved=False;self.started=0;self.photo=None
        w=self.win=tk.Toplevel(parent);w.title("Alphonse · The Art of Exploration 3.0");w.geometry("1050x730");w.minsize(780,570)
        bg=parent.cget("bg");self.bg=bg
        w.configure(bg=bg)
        outer=ttk.Frame(w,padding=14);outer.pack(fill="both",expand=True)
        ttk.Label(outer,text="The Art of Exploration 3.0",font=("Segoe UI",22,"bold")).pack(anchor="w")
        ttk.Label(outer,text="Gemma chooses real browser actions and studies artwork using your installed local model.").pack(anchor="w",pady=(0,8))
        urls=ex.mission_urls(initial)
        self.url=tk.StringVar(value=urls[0] if urls else "")
        line=ttk.Frame(outer);line.pack(fill="x")
        ttk.Label(line,text="Website").pack(side="left")
        self.url_entry=ttk.Entry(line,textvariable=self.url);self.url_entry.pack(side="left",fill="x",expand=True,padx=8)
        ttk.Button(line,text="Internet settings",command=settings).pack(side="right")
        ttk.Label(outer,text="Research assignment").pack(anchor="w",pady=(7,2))
        self.task=tk.Text(outer,height=4,wrap="word",font=("Segoe UI",10),bg="#fff8f9",fg="#322332",undo=True)
        self.task.pack(fill="x");self.task.insert("1.0",initial if initial and initial.strip() not in urls else ex.DEFAULT_TASK)
        controls=ttk.Frame(outer);controls.pack(fill="x",pady=7)
        self.pages=tk.IntVar(value=6);self.images=tk.IntVar(value=8)
        for name,var,maximum in (("Pages",self.pages,12),("Captures",self.images,16)):
            ttk.Label(controls,text=name).pack(side="left",padx=(0,5))
            ttk.Spinbox(controls,from_=1,to=maximum,textvariable=var,width=4,state="readonly").pack(side="left",padx=(0,12))
        self.go=ttk.Button(controls,text="Start website study",style="Accent.TButton",command=self.start);self.go.pack(side="left",padx=4)
        self.stop=ttk.Button(controls,text="Stop",command=self.stop_study,state="disabled");self.stop.pack(side="left")
        self.pause_btn=ttk.Button(controls,text="Pause",command=self.toggle_pause,state="disabled");self.pause_btn.pack(side="left",padx=5)
        # ALPHONSE_EXPLORATION_AGENT_3
        budget=ttk.Frame(outer);budget.pack(fill="x",pady=(0,5))
        self.research_model=tk.StringVar(value="Configured (local)")
        ttk.Label(budget,text="Local model").pack(side="left")
        ttk.Combobox(budget,textvariable=self.research_model,values=("Configured (local)","gemma3:4b","gemma3:12b","gemma3:27b"),state="readonly",width=20).pack(side="left",padx=5)
        self.actions=tk.IntVar(value=24);self.minutes=tk.IntVar(value=15)
        for name,var,low,high in (("Actions",self.actions,4,60),("Minutes",self.minutes,2,60)):
            ttk.Label(budget,text=name).pack(side="left",padx=(8,3))
            ttk.Spinbox(budget,from_=low,to=high,textvariable=var,width=5,state="readonly").pack(side="left")
        pace=ttk.Frame(outer);pace.pack(fill="x",pady=(0,6))
        ttk.Label(pace,text="Browsing speed").pack(side="left")
        self.speed=tk.StringVar(value="1×")
        speedbox=ttk.Combobox(pace,textvariable=self.speed,state="readonly",values=("0.5×","1×","1.5×","2×","3×"),width=7)
        speedbox.pack(side="left",padx=6);speedbox.bind("<<ComboboxSelected>>",self.change_speed)
        self.mode=tk.StringVar(value="Mode: "+get_mode());ttk.Label(pace,textvariable=self.mode).pack(side="right")
        self.status=tk.StringVar(value="Ready · no browser or GPU started.")
        self.progress=ttk.Progressbar(outer,mode="indeterminate");self.progress.pack(fill="x",pady=(0,4))
        ttk.Label(outer,textvariable=self.status,wraplength=900).pack(anchor="w")
        tabs=ttk.Notebook(outer);tabs.pack(fill="both",expand=True,pady=7)
        activity=ttk.Frame(tabs,padding=7);review=ttk.Frame(tabs,padding=7);evidence=ttk.Frame(tabs,padding=7)
        tabs.add(activity,text="Live activity");tabs.add(evidence,text="Visual evidence");tabs.add(review,text="Report & approval")
        self.tabs=tabs;self.review=review
        def textbox(p,read=False):
            frame=ttk.Frame(p);frame.pack(fill="both",expand=True)
            t=tk.Text(frame,wrap="word",font=("Segoe UI",10),bg="#fff8f9",fg="#322332",undo=not read)
            s=ttk.Scrollbar(frame,command=t.yview);t.config(yscrollcommand=s.set)
            s.pack(side="right",fill="y");t.pack(fill="both",expand=True)
            if read:t.configure(state="disabled")
            return t
        self.activity=textbox(activity,True)
        split=ttk.Panedwindow(evidence,orient="horizontal");split.pack(fill="both",expand=True)
        left=ttk.Frame(split,padding=3);right=ttk.Frame(split,padding=3);split.add(left,weight=1);split.add(right,weight=3)
        self.list=tk.Listbox(left,exportselection=False,font=("Segoe UI",10),bg="#fff8f9",fg="#322332");self.list.pack(fill="both",expand=True)
        self.preview=ttk.Label(right,text="Select a captured image",anchor="center");self.preview.pack(fill="both",expand=True)
        self.details=tk.Text(right,height=6,wrap="word",bg="#fff8f9",fg="#322332");self.details.pack(fill="x");self.details.configure(state="disabled")
        self.list.bind("<<ListboxSelect>>",self.select)
        ttk.Label(review,text="Edit the findings before approving. This saves a sourced note to the existing Green Room journal, not model weights.",wraplength=900).pack(anchor="w",pady=(0,4))
        self.report=textbox(review)
        bottom=ttk.Frame(outer);bottom.pack(fill="x")
        self.approve_btn=ttk.Button(bottom,text="Approve to knowledge journal",command=self.approve,state="disabled");self.approve_btn.pack(side="left")
        self.reading_btn=ttk.Button(bottom,text="Add to Reading Room",command=self.reading_room,state="disabled");self.reading_btn.pack(side="left",padx=5)
        self.folder_btn=ttk.Button(bottom,text="Open evidence folder",command=self.open_folder,state="disabled");self.folder_btn.pack(side="left",padx=7)
        self.load_btn=ttk.Button(bottom,text="Open saved draft…",command=self.load_draft);self.load_btn.pack(side="left")
        ttk.Button(bottom,text="Close",command=self.close).pack(side="right")
        w.protocol("WM_DELETE_WINDOW",self.close);w.after(100,self.poll)

    def log(self,line):
        self.activity.configure(state="normal");self.activity.insert("end",line+"\n");self.activity.see("end");self.activity.configure(state="disabled")
    def start(self):
        if self.active or self.is_busy():return messagebox.showinfo("Wait","Finish the current Green Room task first.",parent=self.win)
        if self.result and not self.approved:
            if not messagebox.askyesno("Start another study?","The previous draft is saved on disk, but not approved. Start a new study?",parent=self.win):return
        mode=self.get_mode()
        if mode==ex.web.OFF:return messagebox.showinfo("Internet is off","Open Internet settings and choose Approved websites or Open web first.",parent=self.win)
        urls=ex.mission_urls(self.url.get())
        if len(urls)!=1:return messagebox.showerror("Website","Enter one public HTTPS link.",parent=self.win)
        url=urls[0];task=self.task.get("1.0","end-1c").strip() or ex.DEFAULT_TASK
        if len(task)>4800:return messagebox.showerror("Assignment","Use up to 4,800 characters for local visual study.",parent=self.win)
        domains=tuple(self.get_domains());host=urlsplit(url).hostname
        extra=""
        if mode==ex.web.APPROVED and not ex.web.matches(host,domains):
            if not messagebox.askyesno("Approve this site for this study?",f"Temporarily allow {host} only for this study? The saved website list is unchanged.",parent=self.win):return
            domains=domains+(host,);extra="\nThis site is temporarily approved."
        if not messagebox.askyesno("Start local visual exploration?",f"Browse {host} in a fresh visible browser, save captured images locally and analyze with your selected installed local Gemma? No RunPod or search API. Same-site page navigation. Public static CDN assets may load in either online mode. {mode}.{extra}",parent=self.win):return
        try:pages=self.pages.get();images=self.images.get();actions=self.actions.get();minutes=self.minutes.get();model=self.research_model.get()
        except tk.TclError:return messagebox.showerror("Study settings","Choose valid page and capture counts.",parent=self.win)
        self.cancel.clear();self.motion.paused.clear();self.change_speed();self.result=None;self.approved=False;self.active=True;self.set_busy(True);self.started=time.monotonic()
        self.go.configure(state="disabled");self.stop.configure(state="normal");self.pause_btn.configure(state="normal",text="Pause");self.approve_btn.configure(state="disabled");self.reading_btn.configure(state="disabled");self.folder_btn.configure(state="disabled");self.load_btn.configure(state="disabled")
        self.progress.start(15);self.status.set("Opening browser…");self.list.delete(0,"end");self.report.delete("1.0","end")
        self.preview.configure(image="",text="Awaiting captures");self.photo=None;self.log("New study: "+url);self.tabs.select(0)
        def worker():
            try:self.events.put(("done",ex.study(self.backstage,self.brain,url,task,mode,domains,self.cancel,lambda x:self.events.put(("progress",x)),pages,images,control=self.motion,model=model,action_limit=actions,minutes=minutes)))
            except Exception as err:self.events.put(("error","Study stopped." if self.cancel.is_set() else str(err)))
        threading.Thread(target=worker,daemon=False).start()

    def change_speed(self,_=None):
        self.motion.set_speed(float(self.speed.get().rstrip("×")))

    def toggle_pause(self):
        if not self.active or self.cancel.is_set():return
        if self.motion.paused.is_set():
            self.motion.paused.clear();self.pause_btn.configure(text="Pause")
            self.log("Resumed by artist.");self.status.set("Resuming…")
        else:
            self.motion.paused.set();self.pause_btn.configure(text="Resume")
            self.log("Pause requested. Current network/model operation may finish first.")
            self.status.set("Paused at the next safe checkpoint.")

    def stop_study(self):
        self.cancel.set();self.motion.paused.clear();self.pause_btn.configure(state="disabled",text="Pause");self.stop.configure(state="disabled");self.status.set("Stopping after the active browser/model operation…")

    def finish(self):
        self.active=False;self.motion.paused.clear();self.pause_btn.configure(state="disabled",text="Pause");self.set_busy(False);self.progress.stop()
        self.go.configure(state="normal");self.stop.configure(state="disabled");self.load_btn.configure(state="normal")

    def show_result(self,data):
        self.result=data;self.approved=bool(data.get("approved_id"))
        self.report.delete("1.0","end");self.report.insert("1.0",data.get("approved_note",data["report"]))
        self.list.delete(0,"end")
        for r in data["records"]:self.list.insert("end",f'{r["id"]}. {r["kind"]} · {r["title"][:35]}')
        self.folder_btn.configure(state="normal");self.approve_btn.configure(state="disabled" if self.approved else "normal")
        self.reading_btn.configure(state="normal" if self.approved else "disabled")
        self.tabs.select(self.review);self.status.set("Previously approved." if self.approved else "Draft ready · inspect evidence and edit before approval.")

    def poll(self):
        if not self.win.winfo_exists():return
        self.mode.set("Mode: "+self.get_mode())
        if self.active and self.get_mode()==ex.web.OFF and not self.cancel.is_set():self.stop_study()
        while True:
            try:kind,value=self.events.get_nowait()
            except queue.Empty:break
            if kind=="progress":
                self.log(value)
                if not self.motion.paused.is_set() and not self.cancel.is_set():self.status.set(f"{int(time.monotonic()-self.started)}s · {value}")
            elif kind=="done":
                self.finish();self.show_result(value);self.log("Report saved locally; awaiting approval.")
            else:
                self.finish();self.log("Error: "+value);self.status.set(value)
        self.win.after(150,self.poll)

    def select(self,_=None):
        if not self.result or not self.list.curselection():return
        from PIL import Image,ImageTk
        r=self.result["records"][self.list.curselection()[0]]
        try:
            with Image.open(Path(self.result["folder"])/r["file"]) as im:
                im.thumbnail((600,300));self.photo=ImageTk.PhotoImage(im,master=self.win)
            self.preview.configure(image=self.photo,text="")
        except Exception as err:self.preview.configure(image="",text=str(err))
        self.details.configure(state="normal");self.details.delete("1.0","end");self.details.insert("1.0",r["url"]+"\n"+r["observation"]);self.details.configure(state="disabled")

    def approve(self):
        if not self.result or self.approved or self.active:return
        note=self.report.get("1.0","end-1c")
        if not messagebox.askyesno("Approve research note?","Save these edited findings and sources into Alphonse's existing research journal? The images and full evidence remain local.",parent=self.win):return
        try:
            if self.is_busy():raise RuntimeError("Finish the current Green Room task first.")
            id=ex.approve(self.backstage,self.result,note)
            self.approved=True;self.approve_btn.configure(state="disabled");self.status.set(f"Approved · research note #{id}")
            self.result.update(approved_id=id,approved_note=note);self.reading_btn.configure(state="normal")
            import json
            (Path(self.result["folder"])/"draft.json").write_text(json.dumps(self.result,ensure_ascii=False,indent=2),encoding="utf-8")
        except Exception as err:messagebox.showerror("Approval",str(err),parent=self.win)

    def reading_room(self):
        if not self.result or not self.approved or self.active:return
        if self.is_busy():return messagebox.showinfo("Wait","Finish the active Green Room task first.",parent=self.win)
        if not messagebox.askyesno("Add reviewed research to Reading Room?","Register the approved note as a local Markdown reference in Librarian? Keyword retrieval is available; vector indexing is deferred to the existing Reading Room controls.",parent=self.win):return
        try:
            result=ex.add_to_reading_room(self.backstage,self.result)
            self.status.set("Reading Room reference registered · "+str(result.get("chunks",0))+" passages · index deferred.")
            self.reading_btn.configure(state="disabled")
        except Exception as err:messagebox.showerror("Reading Room",str(err),parent=self.win)

    def load_draft(self):
        if self.active:return
        import json
        root=Path(self.backstage)/"output"/"director-greenroom"/"exploration"
        path=filedialog.askopenfilename(parent=self.win,initialdir=str(root),title="Open saved study draft",filetypes=[("Study draft","draft.json")])
        if not path:return
        try:
            p=Path(path).resolve()
            if not p.is_relative_to(root.resolve()):raise ValueError("Choose a draft inside your local exploration folder.")
            data=json.loads(p.read_text(encoding="utf-8"));data["folder"]=str(p.parent)
            for r in data["records"]:
                if not re.fullmatch(r"capture-\d{2}\.png",r["file"]):raise ValueError("Invalid capture name.")
                if not (p.parent/r["file"]).is_file():raise ValueError("Capture missing.")
            self.show_result(data)
        except Exception as err:messagebox.showerror("Open draft",str(err),parent=self.win)

    def open_folder(self):
        if not self.result:return
        p=self.result["folder"]
        if os.name=="nt":os.startfile(p)
        elif sys.platform=="darwin":subprocess.Popen(["open",p])
        else:subprocess.Popen(["xdg-open",p])

    def close(self):
        if self.active:self.stop_study();self.status.set("Stopping study; close after it finishes.");return
        self.win.destroy()
