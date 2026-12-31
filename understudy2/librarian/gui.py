"""Local Reading Room; background worker keeps the GUI responsive."""
import queue, threading, tkinter as tk
from tkinter import ttk, filedialog, messagebox
import json, os, subprocess, sys
from . import books, classified_chunks, import_book, scan, search, index_book, set_enabled, history, retrieval_history, inbox
from .. import knowing as k
from . import catalog

def launch(backstage):
    root=tk.Tk();root.title("Understudy · Alphonse's Reading Room 2.0");root.geometry("1120x750");root.minsize(800,520)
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
    ttk.Label(root,text="ALPHONSE  /  THE READING ROOM 2.0",font=("Georgia",23),foreground="#e9c484").pack(anchor="w",padx=22,pady=(18,4))
    ttk.Label(root,text="Automatic study · diagnostic and reference pages remain accessible, but are not live instructions").pack(anchor="w",padx=23,pady=(0,12))
    status=tk.StringVar(value="Ready");ttk.Label(root,textvariable=status,wraplength=1000).pack(side="bottom",fill="x",padx=18,pady=10)
    tabs=ttk.Notebook(root);tabs.pack(fill="both",expand=True,padx=18,pady=4)
    lib=ttk.Frame(tabs,padding=12);find=ttk.Frame(tabs,padding=12);log=ttk.Frame(tabs,padding=12)
    tabs.add(lib,text="Books");tabs.add(find,text="Search lessons");tabs.add(log,text="Retrieval history")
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
    bt=tree(lib,("Book","Topic","Passages","Study","Diagnostic","Runtime"),(370,100,75,75,80,90))
    pt=tree(lib,("Passage","Page","Type","Chapter"),(245,65,110,390))
    detail=text(lib);detail.pack(fill="both",expand=True,pady=6)
    def refresh(_=None):
        current=choose(bt);clear(bt);bookrows.clear()
        for r in books(backstage):
            bookrows[r["id"]]=r;bt.insert("","end",iid=r["id"],values=(r["title"],r["topic"],r["passages"],r["study_passages"],r["diagnostic_passages"],"Enabled" if r["enabled"] else "Disabled"))
        if current in bookrows:bt.selection_set(current);load_passages()
        else:clear(pt);passagerows.clear();show(detail,"Select a book and passage to inspect its actual text.")
    def load_passages(*_):
        clear(pt);passagerows.clear();bid=choose(bt)
        if not bid:return
        for r in classified_chunks(backstage,bid):
            passagerows[r["id"]]=r;pt.insert("","end",iid=r["id"],values=(r["id"],r["page"] or "—",r["passage_type"],r["chapter"]))
    def inspect(*_):
        r=passagerows.get(choose(pt))
        if r:show(detail,f'{r["passage_type"].upper()} · Live study: {"yes" if r["live_eligible"] and r["enabled"] else "no"}\n\n'+r["body"]+("\n\nSTUDY EXCERPT\n"+r["study_excerpt"] if r["study_excerpt"] else ""))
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
    for label,fn in [("Import books",import_file),("Scan inbox",do_scan),("Open inbox",open_inbox),("Enable / disable",toggle),("Index / refresh",reindex)]:
        ttk.Button(controls,text=label,command=fn).pack(side="left",padx=2)
    bar=ttk.Frame(find);bar.pack(fill="x",pady=(0,10))
    query=tk.StringVar();scope=tk.StringVar(value="all");keyword=tk.BooleanVar(value=False)
    entry=ttk.Entry(bar,textvariable=query);entry.pack(side="left",fill="x",expand=True,padx=(0,8))
    ttk.Combobox(bar,textvariable=scope,values=("all","imported","doctrine","playbook","seeing","command"),state="readonly",width=13).pack(side="left")
    ttk.Checkbutton(bar,text="Keywords only",variable=keyword).pack(side="left",padx=6)
    filters=ttk.Frame(find);filters.pack(fill="x",pady=(0,8))
    purpose=tk.StringVar(value="study");topic=tk.StringVar(value="auto");selected_book=tk.BooleanVar();disabled=tk.BooleanVar()
    ttk.Label(filters,text="Purpose").pack(side="left")
    ttk.Combobox(filters,textvariable=purpose,values=catalog.PURPOSES,state="readonly",width=12).pack(side="left",padx=5)
    ttk.Label(filters,text="Topic").pack(side="left")
    ttk.Combobox(filters,textvariable=topic,values=catalog.TOPICS,state="readonly",width=12).pack(side="left",padx=5)
    ttk.Checkbutton(filters,text="Selected book",variable=selected_book).pack(side="left",padx=5)
    ttk.Checkbutton(filters,text="Include disabled",variable=disabled).pack(side="left",padx=5)
    st=tree(find,("Title","Volume","Type","Page","Rank"),(450,90,100,65,80));sd=text(find);sd.pack(fill="both",expand=True,pady=8)
    def results(result):
        clear(st);searchrows.clear()
        for i,r in enumerate(result["results"]):
            iid=str(i);searchrows[iid]=r;st.insert("","end",iid=iid,values=(r["title"],r["volume"],r.get("passage_type","built-in"),r["page"] or "—",r.get("routed_score",r["fusion"])))
        status.set(f'{result["mode"]}: {len(result["results"])} results. '+str(result.get("fallback_reason") or ""))
    def do_search(*_):
        q=query.get();s=scope.get();semantic=not keyword.get()
        bid=choose(bt) if selected_book.get() else None
        if selected_book.get() and not bid:status.set("Select a book in Books first.");return
        p,t,d=purpose.get(),topic.get(),disabled.get()
        if q.strip():task("Searching local lessons…",lambda:search(backstage,q,s,semantic,purpose=p,topic=t,book=bid,include_disabled=d),results)
    def browse():
        v=scope.get();bid=choose(bt) if selected_book.get() else None
        if selected_book.get() and not bid:status.set("Select a book in Books first.");return
        p,t,d=purpose.get(),topic.get(),disabled.get()
        def collect():
            output=[]
            if not bid and p!="diagnostic":
                docs=[doc for name in [*k.installed(),"seeing"] if v in ("all",name) for doc in k.corpus(name)]
                output.extend({"title":doc.title,"volume":doc.volume,**doc.entry(),"fusion":"—","passage_type":"built-in"} for doc in docs)
            if v in ("all","imported"):
                for r in catalog.select(classified_chunks(backstage,bid),p,"general" if t=="auto" else t,include_disabled=d):
                    output.append({"title":r["title"],"volume":"imported","page":r["page"],"id":r["id"],"advice":r["study_excerpt"] if p=="study" else r["body"],"fusion":"—","topic":r["topic"],"passage_type":r["passage_type"],"live_eligible":r["live_eligible"]})
            return {"mode":"browse","results":output}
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
