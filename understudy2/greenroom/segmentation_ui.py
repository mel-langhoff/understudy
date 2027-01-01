"""Compact child window reuses verified Florence evidence, not a new photo."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
from io import BytesIO
import queue, threading, shutil, hashlib
from . import segmentation as sam

def open_panel(parent):
    existing = getattr(parent,"sam_panel",None)
    if existing and existing.w.winfo_exists(): existing.w.lift();return
    if parent.active or parent.is_busy(): messagebox.showinfo("SAM","Wait for the current inspection to finish.",parent=parent.window);return
    rows=sam.choices(parent.output,parent.images)
    if not rows or not parent.run_id:
        messagebox.showinfo("SAM","First run Florence Locate named feature or Object detection. A completed box is required.",parent=parent.window);return
    parent.sam_panel=Panel(parent,rows)

class Panel:
    def __init__(self,p,rows):
        self.p=p;self.rows=rows;self.origin=p.run_id;self.active=False;self.cancel=threading.Event();self.events=queue.Queue()
        self.result=None;self.rid=None;self.plan=None;self.picture=None;self.approved=None
        self.w=w=tk.Toplevel(p.window);w.title("Alphonse · The Art of Segmentation");w.geometry("920x650");w.minsize(560,440)
        outer=ttk.Frame(w,padding=8);outer.pack(fill="both",expand=True)
        ttk.Label(outer,text="The Art of Segmentation",font=("Georgia",17,"bold")).pack(anchor="w")
        self.status=tk.StringVar(value="Choose a Florence box and run SAM locally.")
        ttk.Label(outer,textvariable=self.status,wraplength=780).pack(fill="x",pady=3)
        footer=ttk.Frame(outer);footer.pack(side="bottom",fill="x",pady=4)
        self.runbtn=ttk.Button(footer,text="Approve & segment",command=self.run);self.runbtn.pack(side="left")
        self.stopbtn=ttk.Button(footer,text="Stop",command=self.stop,state="disabled");self.stopbtn.pack(side="left",padx=3)
        self.approvebtn=ttk.Button(footer,text="Approve mask",command=self.approve,state="disabled");self.approvebtn.pack(side="left",padx=3)
        self.savebtn=ttk.Button(footer,text="Export PNG",command=self.save,state="disabled");self.savebtn.pack(side="left",padx=3)
        self.rejectbtn=ttk.Button(footer,text="Reject",command=self.reject,state="disabled");self.rejectbtn.pack(side="left")
        opts=ttk.Frame(outer);opts.pack(fill="x")
        self.box=ttk.Combobox(opts,state="readonly",values=[f"{i+1}. {r[0]} · {r[1]} · {tuple(round(v) for v in r[2])}" for i,r in enumerate(rows)]);self.box.pack(fill="x",pady=2);self.box.current(0)
        row=ttk.Frame(opts);row.pack(fill="x")
        self.model=ttk.Combobox(row,values=list(sam.MODELS),state="readonly",width=15);self.model.current(0);self.model.pack(side="left")
        self.candidate=ttk.Combobox(row,state="disabled",width=27);self.candidate.pack(side="left",padx=4)
        self.view=tk.StringVar(value="Overlay")
        for name in ("Overlay","Binary"):
            ttk.Radiobutton(row,text=name,value=name,variable=self.view,command=self.draw).pack(side="left")
        self.canvas=tk.Canvas(outer,bg="#ffffff",highlightthickness=0);self.canvas.pack(fill="both",expand=True,pady=5)
        self.canvas.bind("<Configure>",lambda _:self.draw());self.box.bind("<<ComboboxSelected>>",self.reset)
        self.model.bind("<<ComboboxSelected>>",self.reset);self.candidate.bind("<<ComboboxSelected>>",self.changed)
        w.protocol("WM_DELETE_WINDOW",self.close);w.after(100,self.poll)
    def reset(self,*_):
        if self.active:return
        self.plan=None;self.result=None;self.approved=None;self.rid=None
        self.candidate.configure(state="disabled",values=[]);self.candidate.set("")
        for b in (self.approvebtn,self.savebtn,self.rejectbtn):b.configure(state="disabled")
        self.status.set("Ready to segment selected Florence box.");self.draw()
    def changed(self,*_):
        self.approved=None;self.savebtn.configure(state="disabled");self.approvebtn.configure(state="normal");self.draw()
    def run(self):
        if self.active or self.p.active or self.p.is_busy():return
        role,label,box,e=self.rows[self.box.current()]
        model=Path(self.p.folder.get())/"sam2"/sam.MODELS[self.model.get()]
        self.plan=sam.Plan(self.origin,role,label,box,e,str(model.resolve()),self.p.py.get())
        plan=self.plan
        if not model.is_file():messagebox.showerror("SAM","Checkpoint missing: "+str(model),parent=self.w);return
        if not messagebox.askyesno("Approve local SAM",f"{label} ({role})\n{model.name}\nBox: {box}\nCPU only. No cloud or source changes. Continue?",parent=self.w):return
        self.active=True;self.result=None;self.approved=None;self.rid=None;self.cancel.clear();self.p.set_busy(True)
        for b in (self.runbtn,self.approvebtn,self.savebtn,self.rejectbtn,self.box,self.model,self.candidate):b.configure(state="disabled")
        self.stopbtn.configure(state="normal");self.status.set("Starting local SAM…")
        def work():
            try:self.events.put(("result",sam.run(plan,plan.digest(),self.p.journal,self.p.brain,self.p.backstage,self.cancel,lambda m:self.events.put(("status",m)))))
            except Exception as e:self.events.put(("error",str(e)))
        threading.Thread(target=work,daemon=False).start()
    def stop(self):self.cancel.set();self.status.set("Stopping local SAM…");self.stopbtn.configure(state="disabled")
    def poll(self):
        while True:
            try:k,v=self.events.get_nowait()
            except queue.Empty:break
            if k=="status":self.status.set(v);continue
            self.active=False;self.p.set_busy(False);self.runbtn.configure(state="normal");self.stopbtn.configure(state="disabled")
            self.box.configure(state="readonly");self.model.configure(state="readonly")
            if k=="error":self.status.set("Segmentation failed.");messagebox.showerror("SAM",v,parent=self.w);continue
            self.rid,self.result=v;self.candidate.configure(state="readonly",values=[f"Mask {i+1} · score {r['predicted_iou']:.3f}" for i,r in enumerate(self.result["candidates"])]);self.candidate.current(0)
            self.status.set("Review mask candidates. Score is SAM's estimate, not verified accuracy.")
            self.approvebtn.configure(state="normal");self.rejectbtn.configure(state="normal");self.draw()
        if self.w.winfo_exists():self.w.after(100,self.poll)
    def mask(self):
        if not self.result:return None
        r=self.result["candidates"][self.candidate.current()];p=Path(self.result["folder"])/r["filename"]
        if hashlib.sha256(p.read_bytes()).hexdigest()!=r["sha256"]:raise RuntimeError("Mask changed since inference")
        return p,r
    def draw(self):
        from PIL import Image,ImageTk,ImageDraw
        self.canvas.delete("all")
        role,label,box,e=self.rows[self.box.current()]
        im=Image.open(BytesIO(e.data)).convert("RGB")
        try:
            if self.result:
                path,_=self.mask()
                with Image.open(path) as m:mask=m.copy()
                if self.view.get()=="Binary":im=mask.convert("RGB")
                else:im=Image.composite(Image.blend(im,Image.new("RGB",im.size,"#8D45B5"),.55),im,mask)
            else:ImageDraw.Draw(im).rectangle(box,outline="#C4204C",width=3)
        except Exception as ex:self.status.set(str(ex));return
        im.thumbnail((max(1,self.canvas.winfo_width()-12),max(1,self.canvas.winfo_height()-12)))
        self.picture=ImageTk.PhotoImage(im,master=self.w);self.canvas.create_image(self.canvas.winfo_width()/2,self.canvas.winfo_height()/2,image=self.picture)
    def approve(self):
        if self.active or not self.result:return
        try:
            p,r=self.mask();self.p.journal.decide(self.rid,"approved",f"Approved {r['filename']} SHA256 {r['sha256']}");self.approved=r["sha256"];self.savebtn.configure(state="normal");self.status.set("Mask approved; export enabled.")
        except Exception as e:messagebox.showerror("Mask",str(e),parent=self.w)
    def reject(self):
        if self.active or not self.result:return
        self.p.journal.decide(self.rid,"rejected","Artist rejected mask candidates");self.approved=None;self.savebtn.configure(state="disabled");self.status.set("Rejected. No artwork changed.")
    def save(self):
        try:
            p,r=self.mask()
            if self.approved!=r["sha256"]:raise RuntimeError("Approve this specific mask first.")
            target=filedialog.asksaveasfilename(parent=self.w,defaultextension=".png",filetypes=[("PNG mask","*.png")],initialfile="approved-mask.png")
            if target:shutil.copyfile(p,target);self.p.journal.event(self.rid,"Approved mask exported: "+Path(target).name);self.status.set("Exported binary mask.")
        except Exception as e:messagebox.showerror("Export",str(e),parent=self.w)
    def close(self):
        if self.active:self.stop();return
        self.w.destroy()
