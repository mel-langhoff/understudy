"""Tk queue panel integrated into the existing Green Room."""
import tkinter as tk
from tkinter import ttk,messagebox
import threading,queue
from . import workload_queue as core

def open_panel(root,backstage,get_attachments,is_busy,set_busy,open_runpod):
    store=core.Queue(backstage)
    win=tk.Toplevel(root);win.title("Alphonse · Empire Workloads");win.geometry("900x640");win.minsize(720,480)
    bg="#211523";fg="#f8e9f2";muted="#d4adca";gold="#efd29d"
    win.configure(bg=bg);win.columnconfigure(0,weight=1);win.rowconfigure(2,weight=1)
    status=tk.StringVar(value="Queue offline. Nothing is sent until you run selected jobs.")
    tk.Label(win,text="Empire Workloads",font=("Georgia",24),fg=gold,bg=bg).grid(row=0,column=0,sticky="w",padx=18,pady=(14,5))
    tk.Label(win,textvariable=status,fg=muted,bg=bg,wraplength=820,justify="left").grid(row=1,column=0,sticky="ew",padx=18)
    frame=tk.Frame(win,bg=bg);frame.grid(row=2,column=0,sticky="nsew",padx=18,pady=10);frame.rowconfigure(0,weight=1);frame.columnconfigure(0,weight=3);frame.columnconfigure(1,weight=2)
    style=ttk.Style(win);style.configure("Workloads.Treeview",background="#fff3f8",fieldbackground="#fff3f8",foreground="#39283a",rowheight=30)
    tree=ttk.Treeview(frame,style="Workloads.Treeview",columns=("title","state","images"),show="headings",selectmode="extended")
    for key,label,w in (("title","Job",220),("state","State",85),("images","Images",55)):
        tree.heading(key,text=label);tree.column(key,width=w,minwidth=50,stretch=key=="title")
    tree.grid(row=0,column=0,sticky="nsew",padx=(0,7))
    detail=tk.Text(frame,wrap="word",bg="#fff3f8",fg="#342135",font=("Segoe UI",10),width=27,state="disabled")
    detail.grid(row=0,column=1,sticky="nsew")
    events=queue.Queue();cancel=threading.Event();working=False;cancelable=False;rows={}
    def refresh():
        nonlocal rows
        selected=set(tree.selection());rows={r["id"]:r for r in store.list()}
        tree.delete(*tree.get_children())
        for r in rows.values():tree.insert("","end",iid=r["id"],values=(r["title"],r["state"],r["image_count"]))
        if selected.intersection(rows):tree.selection_set(*[i for i in selected if i in rows])
        show_detail()
    def show_detail(_=None):
        selected=tree.selection()
        r=rows.get(selected[0]) if selected else None
        msg=(r["title"]+"\n"+r["state"]+"\n\nPROMPT\n"+r["prompt"]+"\n\nRESULT\n"+(r["answer"] or r["error"] or "Not yet run.") if r else "Select a job to read its prompt and result.")
        detail.configure(state="normal");detail.delete("1.0","end");detail.insert("1.0",msg);detail.configure(state="disabled")
    tree.bind("<<TreeviewSelect>>",show_detail)
    def new():
        if working or is_busy():return
        dialog=tk.Toplevel(win);dialog.title("Queue a job");dialog.geometry("620x460");dialog.configure(bg=bg);dialog.transient(win)
        tk.Label(dialog,text="Job title",bg=bg,fg=fg).pack(anchor="w",padx=15,pady=(12,0))
        title=ttk.Entry(dialog);title.pack(fill="x",padx=15,pady=4)
        tk.Label(dialog,text="Prompt for Gemma 27B",bg=bg,fg=fg).pack(anchor="w",padx=15)
        prompt=tk.Text(dialog,height=10,wrap="word");prompt.pack(fill="both",expand=True,padx=15,pady=4)
        imgs=tuple(get_attachments());use=tk.BooleanVar(value=False)
        ttk.Checkbutton(dialog,text=f"Include {len(imgs)} current chat attachment(s) in this job",variable=use,state="normal" if imgs else "disabled").pack(anchor="w",padx=15)
        tk.Label(dialog,text="Images are copied into the private local queue. They go to the Pod only if you approve running this job.",bg=bg,fg=muted,wraplength=570).pack(anchor="w",padx=15,pady=5)
        def add():
            try:
                store.add(title.get(),prompt.get("1.0","end-1c"),tuple(x.jpeg for x in imgs) if use.get() else ())
                dialog.destroy();refresh();status.set("Job saved locally; no cloud request made.")
            except Exception as e:messagebox.showerror("Queue job",str(e),parent=dialog)
        ttk.Button(dialog,text="Add to queue",command=add).pack(fill="x",padx=15,pady=8);title.focus_set()
    def async_task(fn,can_cancel=False):
        nonlocal working,cancelable
        if working or is_busy():return
        working=True;cancelable=can_cancel;set_busy(True);cancel.clear()
        def worker():
            try:events.put(("done",fn()))
            except Exception as e:events.put(("error",str(e)))
        threading.Thread(target=worker,daemon=False).start()
    def run():
        ids=[i for i in tree.selection() if rows[i]["state"]=="queued"]
        if not ids:messagebox.showinfo("Queue","Select queued jobs first (Ctrl+click to select multiple).",parent=win);return
        if len(ids)>core.MAX_BATCH:messagebox.showerror("Batch limit","Select at most 10 queued jobs.",parent=win);return
        count=sum(rows[i]["image_count"] for i in ids)
        if not messagebox.askyesno("Run selected workloads",f"Send {len(ids)} prompts and {count} prepared image(s) to your already-running Gemma 27B Pod over the private tunnel? This uses paid GPU time. No Pod will be started or stopped automatically. Results stay on this laptop until you back them up.",parent=win):return
        status.set("Checking private Gemma tunnel…")
        async_task(lambda:f"Completed {core.run_batch(store,ids,cancel,lambda x:events.put(('progress',x)))} of {len(ids)} jobs. Review queue; stop the Pod when finished.",can_cancel=True)
    def back_up():
        if not messagebox.askyesno("Back up completed results","Upload completed job prompts and answers to your private Alphonse Drive backup folder? Image bytes are not included. Existing local jobs remain.",parent=win):return
        status.set("Verifying backup…");async_task(lambda:"Verified backup: "+core.backup(store))
    def selected_action(fn):
        if working or is_busy():return
        try:
            for i in tree.selection():fn(i)
            refresh()
        except Exception as exc:messagebox.showerror("Job action",str(exc),parent=win)
    def delete():
        if tree.selection() and messagebox.askyesno("Delete jobs","Delete selected jobs and their private local attachment copies? Existing Drive backups are unchanged.",parent=win):selected_action(store.delete)
    def recover():
        if not working and not is_busy():
            if messagebox.askyesno("Recover interrupted jobs","Mark jobs running for more than 10 minutes as failed? Only use if no other Green Room is processing them.",parent=win):
                status.set(f"Recovered {store.recover()} jobs. Use Retry explicitly.");refresh()
    def cancel_batch():
        if working and cancelable:cancel.set();status.set("Cancellation requested; remaining queued jobs will not start.")
        elif working:status.set("Backup in progress; wait for its bounded copy/check commands.")
    def close():
        if working:messagebox.showinfo("Workload active","Cancel or wait for the current operation before closing.",parent=win);return
        win.destroy()
    def poll():
        nonlocal working
        try:
            while True:
                event,message=events.get_nowait();status.set(message)
                if event in ("done","error"):working=False;set_busy(False)
                refresh()
        except queue.Empty:pass
        if win.winfo_exists():win.after(120,poll)
    bar=tk.Frame(win,bg=bg);bar.grid(row=3,column=0,sticky="ew",padx=18,pady=(0,8))
    for i,(label,fn) in enumerate((("Add job",new),("Run selected",run),("Cancel batch",cancel_batch),("Retry",lambda:selected_action(store.retry)),("Delete",delete),("Recover",recover),("Backup results",back_up),("RunPod controls",open_runpod))):
        ttk.Button(bar,text=label,command=fn).grid(row=i//4,column=i%4,sticky="ew",padx=3,pady=3);bar.columnconfigure(i%4,weight=1)
    tk.Label(win,text="Cloud lifecycle stays in After Hours. Verify EXITED when you stop the Pod.",bg=bg,fg=muted).grid(row=4,column=0,sticky="w",padx=18,pady=(0,12))
    refresh();win.protocol("WM_DELETE_WINDOW",close);win.after(120,poll)
    return win
