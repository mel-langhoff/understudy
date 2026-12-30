"""Local Reading Room; background worker keeps the GUI responsive."""
import queue, threading, tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import json, os, subprocess, sys
from . import books, chunks, import_book, scan, search, index_book, set_enabled, approve, history, retrieval_history, inbox
from .. import knowing as k

def launch(backstage):
    root=tk.Tk();root.title("Understudy · Alphonse's Reading Room");root.geometry("1120x750");root.minsize(800,520)
    root.configure(bg="#241b24")
    style=ttk.Style(root);style.theme_use("clam")
    style.configure(".",background="#2b222b",foreground="#f6ead6",font=("Segoe UI",10))
    style.configure("TButton",padding=7,background="#46303c",foreground="#f6ead6")
    style.map("TButton",background=[("active","#79536b")])
    style.configure("Treeview",background="#211a22",fieldbackground="#211a22",foreground="#f6ead6",rowheight=27)
    style.configure("Treeview.Heading",background="#47313a",foreground="#e9c484")
    style.configure("TNotebook.Tab",padding=(15,8),background="#392a35")
    style.map("TNotebook.Tab",background=[("selected","#684758")])
    style.configure("TEntry",fieldbackground="#f6ead6",foreground="#231822")
    ttk.Label(root,text="ALPHONSE  /  THE READING ROOM",font=("Georgia",23),foreground="#e9c484").pack(anchor="w",padx=22,pady=(18,4))
    ttk.Label(root,text="Local library · reviewed advice · original source evidence remains authoritative").pack(anchor="w",padx=23,pady=(0,12))
    status=tk.StringVar(value="Ready");ttk.Label(root,textvariable=status,wraplength=1000).pack(side="bottom",fill="x",padx=18,pady=10)
    tabs=ttk.Notebook(root);tabs.pack(fill="both",expand=True,padx=18,pady=4)
    lib=ttk.Frame(tabs,padding=12);find=ttk.Frame(tabs,padding=12);log=ttk.Frame(tabs,padding=12)
    tabs.add(lib,text="Books & approvals");tabs.add(find,text="Search lessons");tabs.add(log,text="Retrieval history")
    pending=queue.Queue();busy=False;bookrows={};passagerows={};searchrows={}
    def task(label,fn,done=lambda _:None):
        nonlocal busy
        if busy:return
        busy=True;status.set(label)
        def run():
            try:pending.put((done,fn(),None))
            except Exception as e:pending.put((done,None,str(e)))
        threading.Thread(target=run,daemon=True).start()
    def poll():
        nonlocal busy
        try:
            done,result,error=pending.get_nowait();busy=False
            if error:status.set("Error: "+error);messagebox.showerror("Reading Room",error)
            else:
                status.set("Ready")
                try:done(result)
                except Exception as e:status.set(str(e));messagebox.showerror("Reading Room",str(e))
        except queue.Empty:pass
        root.after(100,poll)
    def text(parent):
        t=tk.Text(parent,wrap="word",background="#211a22",foreground="#f6ead6",insertbackground="#f6ead6",font=("Segoe UI",11),padx=12,pady=10,height=9)
        t.configure(state="disabled");return t
    def show(t,s):
        t.configure(state="normal");t.delete("1.0","end");t.insert("1.0",s);t.configure(state="disabled")
    def tree(parent,cols,widths):
        frame=ttk.Frame(parent);frame.pack(fill="both",expand=True)
        t=ttk.Treeview(frame,columns=cols,show="headings",selectmode="browse",height=7)
        for col,w in zip(cols,widths):t.heading(col,text=col);t.column(col,width=w,minwidth=65)
        bar=ttk.Scrollbar(frame,orient="vertical",command=t.yview);t.configure(yscrollcommand=bar.set)
        t.pack(side="left",fill="both",expand=True);bar.pack(side="right",fill="y");return t
    def clear(t):
        for item in t.get_children():t.delete(item)
    def choose(t):return t.selection()[0] if t.selection() else None
    controls=ttk.Frame(lib);controls.pack(fill="x",pady=(0,8))
    bt=tree(lib,("Book","Passages","Approved","Runtime"),(480,100,90,100))
    pt=tree(lib,("Passage","Page","Chapter","Approved"),(260,65,360,90))
    detail=text(lib);detail.pack(fill="both",expand=True,pady=6)
    def refresh(_=None):
        current=choose(bt);clear(bt);bookrows.clear()
        for r in books(backstage):
            bookrows[r["id"]]=r;bt.insert("","end",iid=r["id"],values=(r["title"],r["passages"],r["approved"],"Enabled" if r["enabled"] else "Disabled"))
        if current in bookrows:bt.selection_set(current);load_passages()
        else:clear(pt);passagerows.clear();show(detail,"Select a book and passage to inspect its actual text.")
    def load_passages(*_):
        clear(pt);passagerows.clear();bid=choose(bt)
        if not bid:return
        for r in chunks(backstage,bid):
            passagerows[r["id"]]=r;pt.insert("","end",iid=r["id"],values=(r["id"],r["page"] or "—",r["chapter"],"Yes" if r["advice"] else "No"))
    def inspect(*_):
        r=passagerows.get(choose(pt))
        if r:show(detail,r["body"]+"\n\nApproved advice: "+(r["advice"] or "None"))
    bt.bind("<<TreeviewSelect>>",load_passages);pt.bind("<<TreeviewSelect>>",inspect)
    def import_file():
        paths=filedialog.askopenfilenames(filetypes=[("Textbooks","*.pdf *.txt *.md *.markdown")])
        if paths:task("Importing and indexing textbooks…",lambda:[import_book(backstage,p) for p in paths],refresh)
    def do_scan():
        task("Scanning inbox and indexing new books…",lambda:scan(backstage),lambda result:(refresh(),status.set(json.dumps(result,ensure_ascii=False)[:500] if result else "No new books.")))
    def open_inbox():
        folder=inbox(backstage);folder.mkdir(parents=True,exist_ok=True)
        if sys.platform=="win32":os.startfile(folder)
        elif sys.platform=="darwin":subprocess.Popen(["open",str(folder)])
        else:subprocess.Popen(["xdg-open",str(folder)])
    def toggle():
        bid=choose(bt)
        if bid:set_enabled(backstage,bid,not bookrows[bid]["enabled"]);refresh()
    def reindex():
        bid=choose(bt)
        if bid:task("Indexing selected book…",lambda:index_book(backstage,bid),lambda result:status.set(str(result)))
    def edit():
        cid=choose(pt)
        if not cid:return
        row=passagerows[cid]
        value=simpledialog.askstring("Approve general advice","Write a concise transferable principle (max 600 characters). No subject facts, commands or permissions.",initialvalue=row["advice"] or "",parent=root)
        if value is not None:
            try:approve(backstage,cid,value);load_passages();refresh()
            except ValueError as e:messagebox.showerror("Approval",str(e))
    def revoke():
        cid=choose(pt)
        if cid:approve(backstage,cid,None);load_passages();refresh()
    for label,fn in [("Import books",import_file),("Scan inbox",do_scan),("Open inbox",open_inbox),("Enable / disable",toggle),("Index / refresh",reindex),("Approve advice",edit),("Revoke",revoke)]:
        ttk.Button(controls,text=label,command=fn).pack(side="left",padx=2)
    bar=ttk.Frame(find);bar.pack(fill="x",pady=(0,10))
    query=tk.StringVar();scope=tk.StringVar(value="all");keyword=tk.BooleanVar(value=False)
    entry=ttk.Entry(bar,textvariable=query);entry.pack(side="left",fill="x",expand=True,padx=(0,8))
    ttk.Combobox(bar,textvariable=scope,values=("all","imported","doctrine","playbook","seeing","command"),state="readonly",width=13).pack(side="left")
    ttk.Checkbutton(bar,text="Keywords only",variable=keyword).pack(side="left",padx=6)
    st=tree(find,("Title","Volume","Page","Rank"),(540,100,70,90));sd=text(find);sd.pack(fill="both",expand=True,pady=8)
    def results(result):
        clear(st);searchrows.clear()
        for i,r in enumerate(result["results"]):
            iid=str(i);searchrows[iid]=r;st.insert("","end",iid=iid,values=(r["title"],r["volume"],r["page"] or "—",r["fusion"]))
        status.set(f'{result["mode"]}: {len(result["results"])} results. '+str(result.get("fallback_reason") or ""))
    def do_search(*_):
        q=query.get();s=scope.get();semantic=not keyword.get()
        if q.strip():task("Searching local lessons…",lambda:search(backstage,q,s,semantic),results)
    def browse():
        v=scope.get()
        def collect():
            docs=[d for name in [*k.installed(),"seeing"] if v in ("all",name) for d in k.corpus(name)]
            if v in ("all","imported"):
                from . import lesson
                docs += [lesson(r) for r in chunks(backstage)]
            return {"mode":"browse","results":[{"title":d.title,"volume":d.volume,**d.entry(),"fusion":"—"} for d in docs]}
        task("Browsing educational passages…",collect,results)
    def toggle_volume():
        v=scope.get()
        if v not in [*k.installed(),"seeing"]:
            status.set("Choose a built-in volume first.");return
        path=k.home(backstage)/"seeing-disabled" if v=="seeing" else backstage/"output"/("director-"+v)/"disabled"
        if path.exists():path.unlink();status.set(v+" enabled")
        else:path.parent.mkdir(parents=True,exist_ok=True);path.touch();status.set(v+" disabled")
    ttk.Button(bar,text="Search",command=do_search).pack(side="left")
    ttk.Button(bar,text="Browse",command=browse).pack(side="left")
    ttk.Button(bar,text="Toggle volume",command=toggle_volume).pack(side="left")
    entry.bind("<Return>",do_search)
    st.bind("<<TreeviewSelect>>",lambda *_:show(sd,json.dumps(searchrows.get(choose(st),{}),ensure_ascii=False,indent=2)))
    ld=text(log);ld.pack(fill="both",expand=True)
    ttk.Button(log,text="Refresh retrieval history",command=lambda:show(ld,json.dumps({"last":k.diagnostics(backstage),"history":retrieval_history(backstage),"imported":history(backstage)},ensure_ascii=False,indent=2))).pack(anchor="w",pady=8)
    def auto_scan():
        if not busy:task("Checking for new textbooks…",lambda:scan(backstage),lambda result:refresh() if result else None)
        root.after(15000,auto_scan)
    refresh();poll();root.after(150,auto_scan);root.mainloop()
