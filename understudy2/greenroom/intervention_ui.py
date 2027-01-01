"""Compact journal-backed regional comparison; all model work remains in Perception/SAM."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog
from pathlib import Path
import json
from PIL import ImageTk
from . import intervention as core

def open_panel(parent):
    existing=getattr(parent,"intervention_panel",None)
    if existing and existing.w.winfo_exists():existing.w.lift();existing.refresh();return
    parent.intervention_panel=Panel(parent)

class Panel:
    def __init__(self,p):
        self.p=p;self.journal=p.journal;self.plan=None;self.report=None;self.rid=None;self.pics=[]
        self.w=w=tk.Toplevel(p.window);w.title("Alphonse · The Art of Intervention");w.geometry("1100x690");w.minsize(680,480)
        shell=ttk.Frame(w,padding=8);shell.pack(fill="both",expand=True)
        ttk.Label(shell,text="The Art of Intervention",font=("Georgia",18,"bold")).pack(anchor="w")
        self.status=tk.StringVar(value="Choose two approved masks from one Florence inspection.")
        ttk.Label(shell,textvariable=self.status,wraplength=850).pack(fill="x",pady=3)
        footer=ttk.Frame(shell);footer.pack(side="bottom",fill="x",pady=4)
        ttk.Button(footer,text="Compare",command=self.run).pack(side="left")
        self.review_buttons=[]
        for label,decision in (("Approve proposal","approved"),("Needs revision","revise"),("Reject","rejected")):
            b=ttk.Button(footer,text=label,command=lambda d=decision:self.review(d),state="disabled");b.pack(side="left",padx=2);self.review_buttons.append(b)
        self.exportbtn=ttk.Button(footer,text="Export report",command=self.export,state="disabled");self.exportbtn.pack(side="right")
        split=ttk.Panedwindow(shell,orient="horizontal");split.pack(fill="both",expand=True)
        left=ttk.Frame(split,width=300);right=ttk.Frame(split);split.add(left,weight=1);split.add(right,weight=3)
        bg=ttk.Style(w).lookup("TFrame","background") or "#FFF8EB"
        sc=tk.Canvas(left,bg=bg,highlightthickness=0,width=300);bar=ttk.Scrollbar(left,orient="vertical",command=sc.yview);bar.pack(side="right",fill="y");sc.pack(side="left",fill="both",expand=True);sc.configure(yscrollcommand=bar.set)
        controls=ttk.Frame(sc,padding=5);item=sc.create_window(0,0,window=controls,anchor="nw")
        controls.bind("<Configure>",lambda e:sc.configure(scrollregion=sc.bbox("all")))
        sc.bind("<Configure>",lambda e:sc.itemconfigure(item,width=e.width))
        def wheel(e):
            if e.delta:sc.yview_scroll(-1 if e.delta>0 else 1,"units")
            return "break"
        def bind_all_children(widget):
            if not isinstance(widget,ttk.Combobox):widget.bind("<MouseWheel>",wheel,add="+")
            for child in widget.winfo_children():bind_all_children(child)
        sc.bind("<MouseWheel>",wheel)
        ttk.Button(controls,text="Refresh approved masks",command=self.refresh).pack(fill="x",pady=(0,5))
        def combo(label,values=()):
            ttk.Label(controls,text=label).pack(anchor="w")
            c=ttk.Combobox(controls,values=values,state="readonly",width=25);c.pack(fill="x",pady=(0,6));return c
        self.src=combo("Source region");self.cand=combo("Candidate region (same inspection)")
        self.feature=tk.StringVar()
        ttk.Label(controls,text="Feature name").pack(anchor="w");ttk.Entry(controls,textvariable=self.feature).pack(fill="x",pady=(0,6))
        self.material=combo("Material (artist declared)",core.MATERIALS);self.material.current(0)
        self.intent=combo("Desired tonal treatment",core.INTENTS);self.intent.current(0)
        self.confirm=tk.BooleanVar(value=False)
        ttk.Checkbutton(controls,text="Masks depict the same feature",variable=self.confirm).pack(anchor="w",pady=4)
        ttk.Label(controls,text="Inspect both masks before confirming. Black ink on white; use Observe only for other polarity or uncertain intent.",wraplength=250,justify="left").pack(fill="x",pady=5)
        self.view=tk.StringVar(value="Overlay")
        for value in ("Overlay","Original","Binary mask"):ttk.Radiobutton(controls,text=value,value=value,variable=self.view,command=self.draw).pack(anchor="w")
        self.tabs=ttk.Notebook(right);self.tabs.pack(fill="both",expand=True)
        visual=ttk.Frame(self.tabs);notes=ttk.Frame(self.tabs);self.tabs.add(visual,text="Evidence");self.tabs.add(notes,text="Measurements / proposal")
        self.canvases=[]
        for label in ("Source · lavender","Candidate · cherry"):
            col=ttk.Frame(visual);col.pack(side="left",fill="both",expand=True,padx=2)
            ttk.Label(col,text=label).pack(anchor="center")
            c=tk.Canvas(col,bg="#FFFFFF",highlightthickness=0,width=220);c.pack(fill="both",expand=True);c.bind("<Configure>",lambda e:self.draw());self.canvases.append(c)
        self.text=tk.Text(notes,wrap="word",state="disabled",width=45,font=("Consolas",10));sb=ttk.Scrollbar(notes,command=self.text.yview);sb.pack(side="right",fill="y");self.text.configure(yscrollcommand=sb.set);self.text.pack(fill="both",expand=True)
        self.src.bind("<<ComboboxSelected>>",lambda e:self.source_changed())
        self.cand.bind("<<ComboboxSelected>>",lambda e:self.pair_changed())
        for c in (self.material,self.intent):c.bind("<<ComboboxSelected>>",lambda e:self.invalidate())
        for v in (self.feature,self.confirm):v.trace_add("write",lambda *_:self.invalidate())
        self.rows=[];self.sources=[];self.candidates=[];self.images=()
        w.after_idle(lambda:bind_all_children(controls));self.refresh()
    def put(self,s):
        self.text.configure(state="normal");self.text.delete("1.0","end");self.text.insert("1.0",s);self.text.configure(state="disabled")
    def invalidate(self):
        self.plan=None;self.rid=None;self.report=None
        for b in self.review_buttons:b.configure(state="disabled")
        self.exportbtn.configure(state="disabled")
        self.put("Choose matching approved masks and compare. No report currently selected.")
    def refresh(self):
        try:self.rows,skipped=core.catalog(self.journal)
        except Exception as e:messagebox.showerror("Intervention",str(e),parent=self.w);return
        self.sources=[r for r in self.rows if r.role=="source" and any(c.role=="candidate" and c.origin==r.origin for c in self.rows)]
        self.src.configure(values=[r.caption() for r in self.sources]);self.src.set("")
        if self.sources:self.src.current(0)
        self.source_changed()
        if not self.sources:self.status.set("No paired approved masks. Run Florence with both images, segment and approve each role, then Refresh.")
        else:self.status.set(f"{len(self.sources)} source mask(s) with candidate(s); {skipped} invalid receipts skipped. Confirm the same feature.")
    def source_changed(self):
        self.candidates=[]
        if self.src.current()>=0:
            r=self.sources[self.src.current()];self.candidates=[c for c in self.rows if c.role=="candidate" and c.origin==r.origin]
            self.feature.set(r.query or r.label)
        self.cand.configure(values=[r.caption() for r in self.candidates]);self.cand.set("")
        if self.candidates:self.cand.current(0)
        self.pair_changed()
    def pair_changed(self):
        self.confirm.set(False);self.invalidate();self.images=()
        if self.src.current()>=0 and self.cand.current()>=0:
            try:self.images=(core.load(self.journal,self.sources[self.src.current()]),core.load(self.journal,self.candidates[self.cand.current()]))
            except Exception as e:self.status.set(str(e))
        self.draw()
    def draw(self):
        if not hasattr(self,"canvases"):return
        self.pics=[]
        for i,c in enumerate(self.canvases):
            c.delete("all")
            if i>=len(self.images):continue
            im,mask=self.images[i]
            if self.view.get()=="Overlay":im=core.overlay(im,mask,("#8D45B5","#C4204C")[i])
            elif self.view.get()=="Binary mask":im=mask.convert("RGB")
            else:im=im.copy()
            im.thumbnail((max(1,c.winfo_width()-8),max(1,c.winfo_height()-8)))
            pic=ImageTk.PhotoImage(im,master=self.w);self.pics.append(pic);c.create_image(c.winfo_width()/2,c.winfo_height()/2,image=pic)
    def run(self):
        if self.p.active or self.p.is_busy():messagebox.showinfo("Intervention","Wait for current model work to finish.",parent=self.w);return
        try:
            if self.src.current()<0 or self.cand.current()<0:raise ValueError("Select a source and candidate mask")
            plan=core.propose(self.sources[self.src.current()],self.candidates[self.cand.current()],self.feature.get(),self.material.get(),self.intent.get(),self.confirm.get())
            if not messagebox.askyesno("Approve comparison",f"{plan.feature}\n{plan.material} · {plan.intent}\nCompare independently approved masks on CPU? No artwork changes.",parent=self.w):return
            self.invalidate();self.rid,self.report=core.execute(plan,plan.digest(),self.journal);self.plan=plan
            r=self.report;s=r["source"];c=r["candidate"];d=r["delta_candidate_minus_source"]
            lines=[r["finding"],"Advisory — not an artistic failure verdict","",f"Feature: {plan.feature}",f"Artist material: {plan.material} · {plan.intent}","",
                   "Measurement                      Source     Candidate     Δ",
                   f"Mean (0–255)                 {s['mean']:8.2f} {c['mean']:10.2f} {d['mean']:+9.2f}",
                   f"Median (0–255)               {s['median']:8.2f} {c['median']:10.2f} {d['median']:+9.2f}",
                   f"Near black (0–32) %          {s['near_black_pct']:8.2f} {c['near_black_pct']:10.2f} {d['near_black_pct']:+9.2f}",
                   f"Near white (223–255) %       {s['near_white_pct']:8.2f} {c['near_white_pct']:10.2f} {d['near_white_pct']:+9.2f}",
                   f"Midtones %                   {s['midtone_pct']:8.2f} {c['midtone_pct']:10.2f} {d['midtone_pct']:+9.2f}",
                   f"Mask pixels                  {s['pixels']} / {c['pixels']}",
                   f"Mask coverage %               {s['coverage_pct']:.2f} / {c['coverage_pct']:.2f}",
                   f"P10–P90                      {s['p10']:.2f}–{s['p90']:.2f} / {c['p10']:.2f}–{c['p90']:.2f}",
                   "", "Suggested correction:",r["proposal"],"","Limitations:"]+["- "+x for x in r["caveats"]]+["",f"Journal: {self.rid}"]
            self.put("\n".join(lines));self.tabs.select(1);self.status.set("Review measured values and advisory correction; source artwork unchanged.")
            for b in self.review_buttons:b.configure(state="normal")
            self.exportbtn.configure(state="normal")
        except Exception as e:messagebox.showerror("Intervention",str(e),parent=self.w)
    def review(self,decision):
        if not self.report:return
        try:
            if not messagebox.askyesno("Artist review",f"Record {decision} for this proposal? No editing or memory training.",parent=self.w):return
            core.review(self.journal,self.plan,self.rid,self.report,decision)
            self.status.set("Artist decision recorded: "+decision+". No art changed.")
        except Exception as e:messagebox.showerror("Review",str(e),parent=self.w)
    def export(self):
        if not self.report:return
        path=filedialog.asksaveasfilename(parent=self.w,defaultextension=".json",filetypes=[("JSON report","*.json")],initialfile="tonal-comparison.json")
        if not path:return
        try:
            state=self.journal.detail(self.rid)["run"]["decision"]
            Path(path).write_text(json.dumps({**self.report,"artist_decision":state},ensure_ascii=False,indent=2),encoding="utf-8")
            self.status.set("Report exported (artist decision included).")
        except Exception as e:messagebox.showerror("Export",str(e),parent=self.w)
