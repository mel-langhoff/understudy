"""Minimal functional tools; no cosmetic redesign or general chatbot."""
import tkinter as tk
from tkinter import ttk,filedialog,simpledialog,messagebox
from pathlib import Path
from PIL import Image,ImageTk
from .academy import Academy,MATERIALS,PROFILES,STYLES
from .artistry import refinement,lettering

def open_academy(top,academy,material="general",profile="general",style="general"):
    w=tk.Toplevel(top);w.title("The Conservatory • Knowledge and feedback");w.geometry("850x620")
    scopevars=[tk.StringVar(value=x) for x in (material,profile,style)]
    scope=ttk.Frame(w);scope.pack(fill="x")
    for lbl,var,vals in zip(("Material","Subject","Style"),scopevars,(MATERIALS,PROFILES,STYLES)):
        ttk.Label(scope,text=lbl).pack(side="left");ttk.Combobox(scope,textvariable=var,values=vals,state="readonly",width=15).pack(side="left")
    share=tk.BooleanVar(value=False);ttk.Checkbutton(w,text="Include new item in curated exports (only if you can share it)",variable=share).pack(anchor="w")
    view=tk.Listbox(w,height=8);view.pack(fill="both",expand=True,padx=8,pady=4)
    editor=tk.Text(w,height=5,wrap="word");editor.pack(fill="x",padx=8)
    notice=tk.StringVar(value="Select a rule to edit, or import a document and search.")
    ttk.Label(w,textvariable=notice,wraplength=800).pack(fill="x")
    rows=[];kind="rules"
    def get():return editor.get("1.0","end").strip()
    def put(s):editor.delete("1.0","end");editor.insert("1.0",s)
    def show(k,data):
        nonlocal rows,kind
        kind=k;rows=data;view.delete(0,"end")
        for r in rows:
            label=(("Enabled" if r["enabled"] else "Disabled")+" | "+r["body"]) if k=="rules" else r.get("title",r.get("verdict",""))+" | "+r.get("caption",r.get("body",""))[:100]
            view.insert("end",label)
    def refresh():show("rules",academy.rules())
    def sel():
        x=view.curselection()
        return rows[x[0]] if x else None
    def load(_):
        r=sel()
        if not r:return
        put(r.get("body",r.get("caption",r.get("title",""))))
        if kind=="rules":
            for v,k in zip(scopevars,("material","profile","style")):v.set(r[k])
            share.set(bool(r["share"]))
        if kind=="passages":notice.set(f"{r['title']} page {r['page']}; edit excerpt into a concise rule before saving.")
    view.bind("<<ListboxSelect>>",load)
    def safe(fn):
        def f():
            try:fn()
            except Exception as e:messagebox.showerror("Conservatory",str(e),parent=w)
        return f
    def add():
        academy.rule(get(),*(v.get() for v in scopevars),share=share.get());refresh();notice.set("New approved artistic rule saved.")
    def edit():
        r=sel()
        if kind!="rules" or not r:raise ValueError("Select a rule")
        academy.rule(get(),*(v.get() for v in scopevars),id=r["id"],share=share.get(),enabled=True)
        refresh();notice.set("Rule updated and enabled.")
    def remove():
        r=sel()
        if not r:return
        if kind=="rules":academy.disable(r["id"]);refresh()
        elif kind=="documents":academy.delete_document(r["id"]);show("documents",academy.documents())
        elif kind=="references":academy.remove_reference(r["id"]);show("references",academy.references())
    def ingest():
        p=filedialog.askopenfilename(parent=w,filetypes=[("Documents","*.pdf *.txt *.md")])
        if not p:return
        try:academy.ingest(p,share=share.get())
        except RuntimeError:
            if Path(p).suffix.lower()!=".pdf":raise
            exe=filedialog.askopenfilename(parent=w,title="Select existing Python with PyMuPDF/pypdf (e.g. Author Alchemy venv)",filetypes=[("Python","python.exe"),("All","*.*")])
            if not exe:return
            academy.ingest(p,python=exe,share=share.get())
        show("documents",academy.documents());notice.set("Imported searchable text. Documents are evidence, not automatic rules.")
    def search():
        q=simpledialog.askstring("Search","Search your library:",parent=w)
        if q:show("passages",academy.retrieve(q,10))
    def ref():
        p=filedialog.askopenfilename(parent=w,filetypes=[("Images","*.png *.jpg *.webp *.jpeg")])
        if not p:return
        cap=simpledialog.askstring("Reference","Describe what works or fails:",parent=w)
        if not cap:return
        verdict="approved" if messagebox.askyesno("Reference","Approve this as a style example? No = rejected example.",parent=w) else "rejected"
        academy.reference(p,cap,verdict,*(v.get() for v in scopevars),share=share.get())
        show("references",academy.references());notice.set("Visual reference stored; optional critique can use it.")
    def export():
        p=filedialog.asksaveasfilename(parent=w,defaultextension=".json",filetypes=[("Curriculum","*.json")])
        if p:academy.export(p);notice.set("Curated shareable items exported to new file.")
    def import_():
        p=filedialog.askopenfilename(parent=w,filetypes=[("Curriculum","*.json")])
        if p:notice.set(str(academy.import_pack(p)));refresh()
    for buttons in [(("Rules",refresh),("New rule",add),("Save selected rule",edit),("Disable/remove",remove)),
                    (("Import PDF/text",ingest),("Documents",lambda:show("documents",academy.documents())),("Search",search),("Add visual reference",ref),("References",lambda:show("references",academy.references()))),
                    (("Export curated pack",export),("Import pack",import_))]:
        bar=ttk.Frame(w);bar.pack(fill="x")
        for name,fn in buttons:ttk.Button(bar,text=name,command=safe(fn)).pack(side="left",padx=2,pady=3)
    refresh()

def open_refine(top,path):
    with Image.open(path) as f:original=f.convert("L").copy()
    w=tk.Toplevel(top);w.title("Workshop • no generation");w.geometry("700x740")
    preview=tk.Label(w);preview.pack(fill="both",expand=True)
    th=tk.IntVar(value=128);thick=tk.IntVar(value=0);smooth=tk.IntVar(value=0)
    settings=ttk.Frame(w);settings.pack(fill="x")
    current=[None];pending=[None];manual=[None]
    def draw():
        pending[0]=None
        im=refinement(original,th.get(),thick.get(),smooth.get());manual[0]=None
        current[0]=im
        small=im.copy();small.thumbnail((600,500),Image.Resampling.NEAREST)
        pic=ImageTk.PhotoImage(small);preview.configure(image=pic);preview.image=pic
    def change(_):
        if pending[0]:w.after_cancel(pending[0])
        pending[0]=w.after(120,draw)
    for name,var,a,b in [("Shadow threshold",th,0,255),("Line thickness",thick,-3,3),("Smoothing",smooth,0,3)]:
        ttk.Label(settings,text=name).pack(anchor="w")
        tk.Scale(settings,variable=var,from_=a,to=b,orient="horizontal",command=change).pack(fill="x")
    def repair():
        rect=simpledialog.askstring("Lettering","Exact original-image pixel rectangle x,y,width,height:",parent=w)
        if not rect:return
        word=simpledialog.askstring("Lettering","Exact text to typeset:",parent=w)
        if not word:return
        try:
            im=lettering(current[0],tuple(map(int,rect.split(","))),word);current[0]=im
            small=im.copy();small.thumbnail((600,500),Image.Resampling.NEAREST)
            pic=ImageTk.PhotoImage(small);preview.configure(image=pic);preview.image=pic
        except Exception as e:messagebox.showerror("Lettering",str(e),parent=w)
    def save():
        p=filedialog.asksaveasfilename(parent=w,defaultextension=".png",filetypes=[("PNG","*.png")])
        if not p:return
        if Path(p).resolve()==Path(path).resolve() or Path(p).exists():messagebox.showerror("Save","Choose a new filename to preserve originals.",parent=w);return
        current[0].save(p)
    bar=ttk.Frame(w);bar.pack(fill="x")
    ttk.Button(bar,text="Repair lettering (manual box)",command=repair).pack(side="left")
    ttk.Button(bar,text="Save new stencil",command=save).pack(side="right")
    ttk.Label(w,text=f"Original {original.width} × {original.height}px. Slider changes reset manual lettering.").pack()
    draw()
