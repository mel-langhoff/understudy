"""Academy window; study drafts remain unapproved until artist explicitly saves."""
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
import threading,queue,time
from . import academy as core
from . import workload_queue as workloads

def open_panel(root,backstage,brain,get_attachments,is_busy,set_busy,start_research,open_workloads,open_journal):
    store=core.Academy(backstage);jobs=workloads.Queue(backstage)
    win=tk.Toplevel(root);win.title("Alphonse Academy");win.geometry("1050x730");win.minsize(860,600)
    bg="#211523";panel="#35233b";fg="#fff1f5";muted="#d1b2c7";gold="#f3d19a"
    win.configure(bg=bg);win.columnconfigure(0,weight=1);win.rowconfigure(2,weight=1)
    top=tk.Frame(win,bg=bg);top.grid(row=0,column=0,sticky="ew",padx=20,pady=(14,0))
    tk.Label(top,text="Alphonse Academy",font=("Georgia",25),bg=bg,fg=gold).pack(side="left")
    progress=tk.StringVar();tk.Label(top,textvariable=progress,bg=bg,fg=muted).pack(side="right")
    status=tk.StringVar(value="Choose a subject. Study offline, research online, or queue an Empire assignment.")
    tk.Label(win,textvariable=status,bg=bg,fg=muted,wraplength=990,justify="left").grid(row=1,column=0,sticky="ew",padx=20,pady=6)
    area=tk.Frame(win,bg=bg);area.grid(row=2,column=0,sticky="nsew",padx=20,pady=5);area.columnconfigure(1,weight=1);area.rowconfigure(0,weight=1)
    side=tk.Frame(area,bg=panel);side.grid(row=0,column=0,sticky="ns",padx=(0,10))
    tree=tk.Listbox(side,width=32,exportselection=False,bg="#fff3f8",fg="#342435",selectbackground="#9b396a",selectforeground="white",font=("Segoe UI",10),relief="flat")
    tree.pack(fill="both",expand=True,padx=6,pady=6)
    right=tk.Frame(area,bg=panel);right.grid(row=0,column=1,sticky="nsew");right.columnconfigure(0,weight=1);right.rowconfigure(2,weight=1)
    title=tk.StringVar();objective=tk.StringVar()
    tk.Label(right,textvariable=title,fg=gold,bg=panel,font=("Georgia",17,"bold"),anchor="w").grid(row=0,column=0,sticky="ew",padx=10,pady=(10,3))
    tk.Label(right,textvariable=objective,fg=fg,bg=panel,wraplength=660,justify="left",anchor="w").grid(row=1,column=0,sticky="ew",padx=10)
    tabs=ttk.Notebook(right);tabs.grid(row=2,column=0,sticky="nsew",padx=10,pady=10)
    def tab(name):
        frame=tk.Frame(tabs,bg=panel);tabs.add(frame,text=name)
        text=tk.Text(frame,wrap="word",bg="#fff3f8",fg="#342435",font=("Segoe UI",11),undo=True)
        scroll=ttk.Scrollbar(frame,orient="vertical",command=text.yview);text.configure(yscrollcommand=scroll.set)
        text.pack(side="left",fill="both",expand=True);scroll.pack(side="right",fill="y");return text,frame
    draft,draft_frame=tab("Study draft · editable")
    references,ref_frame=tab("Reading receipts")
    exam,exam_frame=tab("Examination")
    review,review_frame=tab("Artist feedback")
    controls=tk.Frame(win,bg=bg);controls.grid(row=3,column=0,sticky="ew",padx=20,pady=(4,2))
    model=tk.StringVar(value="gemma3:4b")
    ttk.Combobox(controls,textvariable=model,values=("gemma3:4b","qwen3:8b"),state="readonly",width=18).pack(side="left",padx=(0,6))
    use_images=tk.BooleanVar(value=False);ttk.Checkbutton(controls,text="Include current chat images",variable=use_images).pack(side="left",padx=5)
    progressrow=tk.Frame(win,bg=bg);progressrow.grid(row=4,column=0,sticky="ew",padx=20,pady=4)
    progressrow.columnconfigure(0,weight=1)
    bar=ttk.Progressbar(progressrow,mode="indeterminate",length=500)
    bar.grid(row=0,column=0,sticky="ew",padx=(0,10))
    elapsed=tk.StringVar(value="Idle")
    tk.Label(progressrow,textvariable=elapsed,bg=bg,fg=gold,width=18,anchor="e").grid(row=0,column=1)
    toolbar=tk.Frame(win,bg=bg);toolbar.grid(row=5,column=0,sticky="ew",padx=18,pady=(2,12))
    events=queue.Queue();cancel=threading.Event();working=False;courses=[];current=None;started=0.0
    def set_text(widget,text,editable=True):
        widget.configure(state="normal");widget.delete("1.0","end");widget.insert("1.0",text);widget.configure(state="normal" if editable else "disabled")
    def reload(select=None):
        nonlocal courses,current
        current=select or current;courses=store.list();tree.delete(0,"end")
        passed=0;approved=0
        for i,row in enumerate(courses):
            p=row["progress"];ok=(p.get("score") or 0)>=80;passed+=ok;approved+=bool(p.get("approved_note"))
            marker="PASS" if ok else "REVIEW" if p.get("exam_answer") else "DRAFT" if p.get("draft") else "QUEUED" if p.get("study_job") or p.get("exam_job") else "NEW"
            tree.insert("end",f"{row['id']} · {marker} · {row['title']}")
            if row["id"]==current:tree.selection_set(i);tree.see(i)
        progress.set(f"{passed}/{len(courses)} exams passed · {approved} lessons approved")
        if not tree.curselection() and courses:tree.selection_set(0)
        display()
    def display(_=None):
        nonlocal current
        if not tree.curselection():return
        r=courses[tree.curselection()[0]];current=r["id"];p=r["progress"]
        title.set(r["title"]);objective.set(r["objective"])
        set_text(draft,p.get("draft","No study draft yet."),True)
        refs=p.get("receipts",[])
        set_text(references,"\n\n".join(f"{x['source']} · {x.get('id','')} · p. {x.get('page','')}\n{x['text']}\n"+ "\n".join(x.get("urls",[])) for x in refs) or "No reading passages retrieved yet.",False)
        if p.get("warnings"):
            references.configure(state="normal");references.insert("end","\n\n"+"\n".join(p["warnings"]));references.configure(state="disabled")
        set_text(exam,"QUESTION\n"+r["question"]+"\n\nAL'S ANSWER\n"+p.get("exam_answer","Not yet examined.")+"\n\nGRADING CRITERIA (not sent to Al)\n"+r["rubric"],False)
        set_text(review,("Score: "+str(p["score"])+"/100\n\n" if p.get("score") is not None else "")+p.get("correction","")+"\n\nApproved journal note: "+str(p.get("approved_note","none"))+"\nStudy workload: "+str(p.get("study_job","none"))+"\nExam workload: "+str(p.get("exam_job","none")),False)
    tree.bind("<<ListboxSelect>>",display)
    def allowed():return not working and not is_busy()
    def selected():
        r=store.get(current)
        if not r:raise ValueError("Select a subject.")
        return r
    def execute(kind,cloud=False):
        nonlocal working,started
        if not allowed():return
        r=selected();cid=r["id"];chosen=model.get()
        images=tuple(x.jpeg for x in get_attachments()) if use_images.get() else ()
        if cloud and r["progress"].get(kind+"_job"):
            try:
                prior,_=jobs.get(r["progress"][kind+"_job"])
                if prior["state"] in ("queued","running"):
                    messagebox.showinfo("Already queued","Use the existing Workloads assignment instead of creating a duplicate.",parent=win);return
            except ValueError:pass
        if cloud and not messagebox.askyesno("Queue offline",f"Add this {kind} assignment to the Empire workload queue? Retrieved reading excerpts and {len(images)} prepared image(s) will be stored locally and sent only when you approve running the workload.",parent=win):return
        if kind=="exam" and r["progress"].get("exam_answer") and not messagebox.askyesno("Replace examination","Replace the previous examination when the new result arrives?",parent=win):return
        working=True;set_busy(True);cancel.clear();started=time.monotonic();bar.configure(mode="indeterminate",value=0);bar.start(12);elapsed.set("Elapsed 0:00");status.set("Reading approved local material…" if kind=="study" else "Preparing examination…")
        def worker():
            try:
                receipts,warnings=core.evidence(backstage,r) if kind=="study" else ([],[])
                task=core.prompt(r,kind,receipts)
                if cancel.is_set():raise RuntimeError("Assignment cancelled.")
                if cloud:
                    job=jobs.add(f"Academy {cid} · {kind}",task,images)
                    fields={kind+"_job":job}
                    if kind=="study":fields.update(receipts=receipts,warnings=warnings)
                    store.update(cid,**fields);message="Queued offline. No Pod started."
                else:
                    answer=core.local_run(backstage,brain,task,chosen,images,cancel,lambda line:events.put(("progress",cid,line)))
                    if cancel.is_set():raise RuntimeError("Assignment cancelled.")
                    events.put(("progress",cid,"Saving answer locally…"))
                    if kind=="study":store.update(cid,draft=answer,receipts=receipts,warnings=warnings);message="Study draft ready for correction and approval."
                    else:store.update(cid,exam_answer=answer,score=None,correction="");message="Examination ready for artist grading."
                events.put(("done",cid,message))
            except Exception as exc:events.put(("error",cid,str(exc)))
        threading.Thread(target=worker,daemon=False).start()
    def import_result():
        if not allowed():return
        r=selected();p=r["progress"]
        try:
            kind=simpledialog.askstring("Import workload result","Type study or exam:",initialvalue="study",parent=win)
            if kind not in ("study","exam"):return
            jid=p.get(kind+"_job")
            if not jid:raise ValueError("No matching queued assignment.")
            job,_=jobs.get(jid)
            if job["state"]!="done":raise ValueError("Workload is not completed: "+job["state"])
            if kind=="study":store.update(current,draft=job["answer"])
            else:store.update(current,exam_answer=job["answer"],score=None,correction="")
            reload(current);status.set("Imported completed workload; review before approval.")
        except Exception as exc:messagebox.showerror("Import",str(exc),parent=win)
    def approve():
        if not allowed():return
        r=selected()
        if not r["progress"].get("draft"):messagebox.showinfo("Study first","Generate or import a study draft first.",parent=win);return
        note=draft.get("1.0","end-1c").strip()
        if not messagebox.askyesno("Approve lesson","Save this edited text to Al's approved knowledge journal? Review facts and citations first. This changes retrievable knowledge, not model weights.",parent=win):return
        try:jid=store.save_lesson(current,note);store.update(current,draft=note);reload(current);status.set(f"Approved lesson #{jid} saved to the existing journal.")
        except Exception as exc:messagebox.showerror("Approve",str(exc),parent=win)
    def save_draft():
        if not allowed():return
        if not selected()["progress"].get("draft"):return
        text=draft.get("1.0","end-1c").strip()
        if len(text)>16000:messagebox.showerror("Draft","Draft too long.",parent=win);return
        store.update(current,draft=text);status.set("Draft edits saved locally (not approved).")
    def grade():
        if not allowed():return
        if not selected()["progress"].get("exam_answer"):messagebox.showinfo("Exam","Run an examination first.",parent=win);return
        score=simpledialog.askinteger("Grade Alphonse","Score 0–100. Passing score: 80.",minvalue=0,maxvalue=100,parent=win)
        if score is None:return
        correction=simpledialog.askstring("Artist feedback","What did he get right or wrong? What should change?",parent=win)
        if not correction:return
        try:store.grade(current,score,correction);reload(current);status.set("Artist grade saved. Feedback is not automatically approved knowledge.")
        except Exception as exc:messagebox.showerror("Grade",str(exc),parent=win)
    def approve_feedback():
        if not allowed():return
        if not messagebox.askyesno("Approve correction","Save your grading correction as an approved lesson in Al's knowledge journal?",parent=win):return
        try:jid=store.approve_feedback(current);reload(current);status.set(f"Approved correction #{jid} saved.")
        except Exception as exc:messagebox.showerror("Correction",str(exc),parent=win)
    def custom():
        if not allowed():return
        fields=[]
        for label in ("Subject title","Learning objective","Examination question","Grading criteria"):
            value=simpledialog.askstring("Custom subject",label,parent=win)
            if not value:return
            fields.append(value)
        try:cid=store.add(*fields);reload(cid)
        except Exception as exc:messagebox.showerror("Subject",str(exc),parent=win)
    def research():
        if not allowed():return
        r=selected()
        if start_research((r["title"]+" in pure binary engraving; practical techniques, source relative values and relevant primary sources")[:200]):status.set("Research started in Green Room. Review and approve its draft there.")
    def cancel_assignment():
        if working:cancel.set();status.set("Cancellation requested…")
    def close():
        if working:messagebox.showinfo("Assignment active","Cancel or wait before closing Academy.",parent=win);return
        win.destroy()
    def poll():
        nonlocal working
        try:
            while True:
                event,cid,msg=events.get_nowait()
                if event=="progress":
                    status.set(msg);continue
                working=False;set_busy(False);bar.stop();bar.configure(mode="determinate",value=100 if event=="done" else 0)
                seconds=int(time.monotonic()-started)
                elapsed.set(("Done " if event=="done" else "Stopped ")+f"{seconds//60}:{seconds%60:02d}")
                reload(cid);status.set(msg)
        except queue.Empty:pass
        if working:
            seconds=int(time.monotonic()-started);elapsed.set(f"Elapsed {seconds//60}:{seconds%60:02d}")
        if win.winfo_exists():win.after(120,poll)
    for i,(label,fn) in enumerate((("Study locally",lambda:execute("study")),("Research subject",research),("Queue Empire study",lambda:execute("study",True)),("Save draft",save_draft),("Approve lesson",approve),("Exam locally",lambda:execute("exam")),("Queue Empire exam",lambda:execute("exam",True)),("Import workload",import_result),("Grade exam",grade),("Approve feedback",approve_feedback),("Cancel assignment",cancel_assignment),("Add subject",custom),("Workloads",open_workloads),("Journal",open_journal))):
        ttk.Button(toolbar,text=label,command=fn).grid(row=i//5,column=i%5,sticky="ew",padx=3,pady=3);toolbar.columnconfigure(i%5,weight=1)
    reload();win.protocol("WM_DELETE_WINDOW",close);win.after(120,poll)
    return win
