"""Standalone Green Room lounge. All model work stays in the existing local chat path."""
from pathlib import Path
import argparse,queue,threading,sys
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
from . import config,memories,remember,edit,forget,set_config,THEMES,KINDS
from .lounge_animation import Animator,command as animation_command
from . import connected,supervisor
BG="#21151f"; PANEL="#33202f"; CHAT="#2a1b28"; TEXT="#f7eadf"; GOLD="#e9c28b"
PINK="#f5a5c9"; MUTED="#c8aab9"; ACCENT="#a44475"; DARK="#150e17"
ASSET=Path(__file__).parent/"assets"/"alphonse-off-duty.png"

def local_brain():
    try:from ..director28 import brain
    except ModuleNotFoundError as e:
        if e.name not in ("understudy2.director28","understudy2.director28.brain"):raise
        from ..artist28 import brain
    return brain

class Conversation:
    """UI-independent controller. No persistent transcript and no executable artwork actions."""
    def __init__(self,backstage,brain=None):
        self.backstage=Path(backstage);self.brain=brain or local_brain()
        self.prefs=self.brain.settings();self.history=[]
    def fast(self,text,model,persona,mode,emit):
        reply=connected.fast_reply(self.backstage,self.brain,text,model,persona,self.history,mode,emit)
        self.history=(self.history+[{"role":"user","content":text},{"role":"assistant","content":reply}])[-6:]
        return reply
    def reply(self,text,model,persona):
        direct=supervisor.respond(self.backstage,text)
        if direct is None:
            from . import handle
            direct=handle(self.backstage,text)
        r={"reply":direct} if direct is not None else self.brain.ask(text,model,persona,{},list(self.history),[],self.backstage,prefs=self.prefs)
        if not isinstance(r,dict) or not isinstance(r.get("reply"),str) or not r["reply"].strip():raise RuntimeError("Local model returned no reply.")
        if direct is None:
            from .reply_style import clean
            r = dict(r, reply=clean(r["reply"]))
        self.history=(self.history+[{"role":"user","content":text},{"role":"assistant","content":r["reply"]}])[-6:]
        return r["reply"]
    def clear(self):self.history=[]

def launch(backstage):
    backstage=Path(backstage).resolve()
    # Verify Green Room and read existing memory without loading a new model.
    config(backstage);con=Conversation(backstage);root=tk.Tk()
    root.title("Alphonse · The Green Room");root.geometry(f"{min(1080,root.winfo_screenwidth()-60)}x{min(680,root.winfo_screenheight()-110)}");root.minsize(700,475);root.configure(bg=BG)
    root.grid_columnconfigure(0,minsize=290);root.grid_columnconfigure(1,weight=1);root.grid_rowconfigure(0,weight=1)
    try:root.tk.call("tk","scaling",max(1.0,float(root.tk.call("tk","scaling"))))
    except tk.TclError:pass
    style=ttk.Style(root);style.theme_use("clam")
    style.configure(".",font=("Segoe UI",10),background=BG,foreground=TEXT)
    style.configure("TButton",padding=(10,8),background=PANEL,foreground=TEXT,bordercolor=PANEL)
    style.map("TButton",background=[("disabled",DARK),("active","#5b334e")],foreground=[("disabled",MUTED)])
    style.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",font=("Segoe UI",10,"bold"))
    style.map("Accent.TButton",background=[("disabled","#4a303c"),("active","#cf5f99")])
    style.configure("TCombobox",fieldbackground=PANEL,foreground=TEXT,background=PANEL,arrowcolor=GOLD,padding=4)
    style.map("TCombobox",fieldbackground=[("readonly",PANEL)],foreground=[("readonly",TEXT)])
    style.configure("Treeview",background=CHAT,fieldbackground=CHAT,foreground=TEXT,rowheight=28)
    style.configure("Treeview.Heading",background=PANEL,foreground=GOLD,font=("Segoe UI",10,"bold"))
    style.map("Treeview",background=[("selected",ACCENT)],foreground=[("selected","white")])
    root.option_add("*TCombobox*Listbox.background",PANEL);root.option_add("*TCombobox*Listbox.foreground",TEXT)
    status=tk.StringVar(value="Ready · local text chat")
    profile=tk.StringVar(value=config(backstage)["theme"])
    current_model=con.prefs.get("model",con.brain.MODELS[0])
    model=tk.StringVar(value=current_model)
    busy=False;closing=False;pending=queue.Queue();memory_window=None
    chat_mode=tk.StringVar(value="Fast CPU");internet=tk.BooleanVar(value=False)
    draft=None;stream_started=False
    portrait=tk.Frame(root,bg=PANEL,width=290);portrait.grid(row=0,column=0,sticky="nsew");portrait.grid_propagate(False)
    portrait.grid_columnconfigure(0,weight=1);portrait.grid_rowconfigure(2,weight=1)
    tk.Label(portrait,text="THE GREEN ROOM",font=("Georgia",15,"bold"),fg=GOLD,bg=PANEL).grid(row=0,column=0,pady=(12,0))
    tk.Label(portrait,text="Alphonse",font=("Georgia",22),fg=TEXT,bg=PANEL).grid(row=1,column=0)
    av=tk.Canvas(portrait,bg=PANEL,highlightthickness=0,width=240,height=100)
    av.grid(row=2,column=0,sticky="nsew",padx=5,pady=3)
    badge=tk.Label(portrait,text="OFF DUTY",bg=PANEL,fg=PINK,font=("Segoe UI",9,"bold"),wraplength=270)
    badge.grid(row=3,column=0,pady=2)
    animator=Animator(av,badge)
    antics=tk.Frame(portrait,bg=PANEL);antics.grid(row=4,column=0,sticky="ew",padx=10,pady=(3,4))
    antics.grid_columnconfigure(0,weight=1);antics.grid_columnconfigure(1,weight=1)
    def play_antics(mode):
        pause.set(False);animator.trigger(mode)
    anim_buttons=[("Dance","dance"),("Make it rain","rain"),("Smoke","smoke"),("Sip wine","wine"),("Bling","bling"),("Surprise me","surprise")]
    for i,(label,mode) in enumerate(anim_buttons):
        ttk.Button(antics,text=label,command=lambda m=mode:play_antics(m)).grid(row=i//2,column=i%2,sticky="ew",padx=2,pady=2)
    auto=tk.BooleanVar(value=True);pause=tk.BooleanVar(value=False)
    toggles=tk.Frame(portrait,bg=PANEL);toggles.grid(row=5,column=0,sticky="ew",padx=10)
    ttk.Checkbutton(toggles,text="Auto antics",variable=auto,command=lambda:setattr(animator.scene,"auto",auto.get())).pack(side="left")
    ttk.Checkbutton(toggles,text="Pause",variable=pause,command=lambda:animator.scene.pause(pause.get())).pack(side="right")
    tk.Label(portrait,text="Character",fg=MUTED,bg=PANEL,anchor="w").grid(row=6,column=0,sticky="ew",padx=14)
    theme_combo=ttk.Combobox(portrait,textvariable=profile,values=list(THEMES),state="readonly")
    theme_combo.grid(row=7,column=0,sticky="ew",padx=14,pady=(2,5))
    def change_theme(_=None):
        try:set_config(backstage,"theme",profile.get());status.set("Character: "+profile.get())
        except Exception as e:status.set(str(e))
    theme_combo.bind("<<ComboboxSelected>>",change_theme)
    mcount=tk.StringVar(value="")
    def refresh_count():
        current=config(backstage);mcount.set(f"{current['memory_count']} personal memories"+(" · disabled" if not current['enabled'] else ""))
        profile.set(current["theme"])
    ttk.Button(portrait,textvariable=mcount,command=lambda:open_memories()).grid(row=8,column=0,sticky="ew",padx=14,pady=(0,8))
    main=tk.Frame(root,bg=BG);main.grid(row=0,column=1,sticky="nsew",padx=16,pady=12)
    main.grid_columnconfigure(0,weight=1);main.grid_rowconfigure(1,weight=1,minsize=40);main.grid_rowconfigure(2,minsize=104)
    header=tk.Frame(main,bg=BG);header.grid(row=0,column=0,sticky="ew",pady=(0,8))
    tk.Label(header,text="After hours",bg=BG,fg=TEXT,font=("Georgia",22)).pack(side="left")
    tk.Label(header,text="Model",fg=MUTED,bg=BG).pack(side="right",padx=(8,0))
    model_combo=ttk.Combobox(header,textvariable=model,values=list(con.brain.MODELS),state="readonly",width=15)
    model_combo.pack(side="right")
    # Compact mode selector on a separate row avoids shrinking the message composer.
    modebar=tk.Frame(main,bg=BG);modebar.grid(row=4,column=0,sticky="ew",pady=(3,0))
    tk.Label(modebar,text="Chat engine",bg=BG,fg=MUTED).pack(side="left")
    modecombo=ttk.Combobox(modebar,textvariable=chat_mode,values=connected.MODES,state="readonly",width=20);modecombo.pack(side="left",padx=6)
    tk.Label(modebar,text="Research → menu",bg=BG,fg=MUTED).pack(side="right")
    log_frame=tk.Frame(main,bg=CHAT,highlightthickness=1,highlightbackground="#4e3447")
    log_frame.grid(row=1,column=0,sticky="nsew")
    log=tk.Text(log_frame,height=1,width=1,wrap="word",bg=CHAT,fg=TEXT,relief="flat",borderwidth=0,padx=18,pady=16,
                font=("Segoe UI",11),spacing1=3,spacing3=4,cursor="arrow",state="disabled")
    scroll=ttk.Scrollbar(log_frame,orient="vertical",command=log.yview);log.configure(yscrollcommand=scroll.set)
    log.pack(side="left",fill="both",expand=True);scroll.pack(side="right",fill="y")
    log.tag_configure("al_name",foreground=GOLD,font=("Segoe UI",11,"bold"),spacing1=12)
    log.tag_configure("mel_name",foreground=PINK,font=("Segoe UI",11,"bold"),spacing1=12)
    log.tag_configure("body",foreground=TEXT,spacing3=9)
    log.tag_configure("error",foreground="#f3b3b6",spacing3=10)
    def append(who,text):
        log.configure(state="normal");log.insert("end",who+"\n","mel_name" if who=="Mel" else "al_name")
        log.insert("end",text+"\n","error" if who=="Status" else "body");log.configure(state="disabled");log.see("end")
    append("Alphonse","Off duty, darling. What's on your mind?")
    compose=tk.Frame(main,bg=BG);compose.grid(row=2,column=0,sticky="ew",pady=(8,0))
    compose.grid_columnconfigure(0,weight=1)
    tk.Label(compose,text="Type a message to Alphonse",bg=BG,fg=PINK,font=("Segoe UI",11,"bold")).grid(row=0,column=0,columnspan=2,sticky="w",pady=(0,3))
    entry=tk.Text(compose,height=3,width=1,wrap="word",bg="#f9eaf2",fg="#251a26",insertbackground="#a44475",font=("Segoe UI",11),
                  relief="flat",borderwidth=0,padx=11,pady=9,undo=True,highlightthickness=1,highlightbackground="#644559")
    entry.grid(row=1,column=0,sticky="nsew")
    def sync_busy(active):
        nonlocal busy,stream_started
        busy=active
        if active:stream_started=False
        modecombo.configure(state="disabled" if busy else "readonly")
        send.configure(state="disabled" if busy else "normal")
        model_combo.configure(state="disabled" if busy else "readonly")
        theme_combo.configure(state="disabled" if busy else "readonly")
        badge.configure(text="THINKING…" if busy else "OFF DUTY")
    def submit():
        if busy:return
        text=entry.get("1.0","end-1c").strip()
        if not text:return
        effect=animation_command(text)
        if effect:
            entry.delete("1.0","end");append("Mel",text);pause.set(False);animator.trigger(effect);append("Alphonse","As you wish, darling.");return
        if len(text)>1800:status.set("Please keep each message to 1,800 characters.");return
        entry.delete("1.0","end");append("Mel",text);sync_busy(True)
        status.set("Alphonse is thinking · local model")
        chosen=model.get();persona=con.prefs.get("persona","Art Director");mode=chat_mode.get()
        def worker():
            try:
                if mode=="Director (original)":answer=con.reply(text,chosen,persona)
                else:answer=con.fast(text,chosen,persona,mode,lambda piece:pending.put(("chunk",piece)))
                pending.put(("done",answer))
            except Exception as exc:pending.put(("error",str(exc)))
        # Keep non-daemon until model/job lock finishes; no abrupt cancellation.
        threading.Thread(target=worker,daemon=False).start()
    send=ttk.Button(compose,text="Send",style="Accent.TButton",command=submit);send.grid(row=1,column=1,sticky="ns",padx=(8,0))
    def enter(event):
        if event.state&0x0001:return None # Shift+Enter inserts newline.
        submit();return "break"
    entry.bind("<Return>",enter)
    root.bind("<Control-l>",lambda _:entry.focus_set())
    bottom=tk.Frame(main,bg=BG);bottom.grid(row=3,column=0,sticky="ew",pady=(5,0))
    tk.Label(bottom,textvariable=status,bg=BG,fg=MUTED,anchor="w",wraplength=520).pack(side="left",fill="x",expand=True)
    tk.Label(bottom,text="Shift+Enter · newline",fg=MUTED,bg=BG,font=("Segoe UI",9)).pack(side="right")
    def chunk(piece):
        nonlocal stream_started
        log.configure(state="normal")
        if not stream_started:
            log.insert("end","Alphonse\n","al_name");stream_started=True
        log.insert("end",piece,"body");log.configure(state="disabled");log.see("end")
    def end_stream():
        if stream_started:
            log.configure(state="normal");log.insert("end","\n");log.configure(state="disabled")
    def poll():
        nonlocal draft
        try:
            for _ in range(100):
                event,value=pending.get_nowait()
                if event=="chunk":chunk(value);status.set("Alphonse is typing…")
                elif event=="done":
                    end_stream()
                    if not stream_started:append("Alphonse",value)
                    sync_busy(False);status.set("Ready · local text chat");refresh_count()
                elif event=="research_done":
                    topic,sources,answer=value
                    end_stream()
                    if not stream_started:append("Alphonse",answer)
                    append("Sources","\n".join(f"{i}. {r['title']} — {r['url']}" for i,r in enumerate(sources,1)))
                    draft=(topic,answer,sources)
                    sync_busy(False);status.set("Draft ready · Research → Review and save draft")
                elif event=="error":
                    end_stream();append("Status",value);sync_busy(False);status.set("Task failed; no research note saved.")
        except queue.Empty:pass
        except Exception as exc:sync_busy(False);status.set(str(exc))
        if not closing:root.after(60,poll)
    def toggle_internet():
        if internet.get() and not messagebox.askyesno("Enable internet research?",
                "Only explicitly approved search topics will go to English Wikipedia. Chat, images, PDFs, memories and local files stay on this computer. Internet access resets to off when you close the lounge.",parent=root):
            internet.set(False)
        status.set("Internet research enabled for this session" if internet.get() else "Internet research off")
    def start_research():
        nonlocal draft
        if busy:status.set("Wait for the current reply.");return
        if not internet.get():
            messagebox.showinfo("Internet off","Enable internet research under the Research menu first.",parent=root);return
        if draft and not messagebox.askyesno("Replace unsaved draft?","Starting a new research task discards the previous unsaved draft. Continue?",parent=root):return
        topic=simpledialog.askstring("Research topic","Enter a public topic (not private information):",parent=root)
        if not topic:return
        try:topic=connected.clean(topic,200)
        except ValueError as exc:messagebox.showerror("Research",str(exc),parent=root);return
        if not messagebox.askyesno("Send this exact topic to Wikipedia?",topic,parent=root):return
        draft=None;append("Mel","Research: "+topic);sync_busy(True);status.set("Searching encyclopedia…")
        chosen=model.get();persona=con.prefs.get("persona","Art Director")
        mode=chat_mode.get()
        if mode=="Director (original)":mode="Fast CPU"
        def worker():
            try:
                sources=connected.research(topic,enabled=True)
                answer=connected.fast_reply(backstage,con.brain,"Research this topic: "+topic,chosen,persona,[],mode,lambda p:pending.put(("chunk",p)),source_rows=sources)
                pending.put(("research_done",(topic,sources,answer)))
            except Exception as exc:pending.put(("error",str(exc)))
        threading.Thread(target=worker,daemon=False).start()
    def review_draft():
        nonlocal draft
        if busy:status.set("Wait for the current task.");return
        if not draft:messagebox.showinfo("No draft","Research a topic first.",parent=root);return
        topic,answer,sources=draft
        win=tk.Toplevel(root);win.title("Review research before saving");win.geometry("740x520")
        tk.Label(win,text=topic,wraplength=650).pack(pady=6)
        note=tk.Text(win,wrap="word",height=10);note.pack(fill="both",expand=True,padx=12);note.insert("1.0",answer)
        tk.Label(win,text="Unverified encyclopedia sources; check and edit the draft before saving.",wraplength=690).pack(pady=4)
        src=tk.Text(win,height=9,wrap="word");src.pack(fill="x",padx=12)
        src.insert("1.0","\n\n".join(f"{r['title']} — {r['url']}\n{r['extract']}" for r in sources));src.configure(state="disabled")
        def save():
            nonlocal draft
            try:
                id=connected.save_note(backstage,topic,note.get("1.0","end-1c"),sources,"research")
                if draft and draft[0]==topic and draft[1]==answer:draft=None
                status.set(f"Research note #{id} saved.");win.destroy()
            except Exception as exc:messagebox.showerror("Research",str(exc),parent=win)
        ttk.Button(win,text="Approve and save",command=save).pack(pady=8)
    def teach():
        topic=simpledialog.askstring("Teach Alphonse","Lesson topic:",parent=root)
        if not topic:return
        lesson=simpledialog.askstring("Teach Alphonse","What should Al remember about this topic?",parent=root)
        if not lesson:return
        try:
            id=connected.save_note(backstage,topic,lesson)
            append("Alphonse",f"Lesson #{id} saved, darling. I'll consult it when relevant in fast chat.")
        except Exception as exc:messagebox.showerror("Journal",str(exc),parent=root)
    def open_journal():
        win=tk.Toplevel(root);win.title("Research & lessons journal");win.geometry("800x500")
        pane=tk.Frame(win);pane.pack(fill="both",expand=True,padx=10,pady=8)
        box=tk.Listbox(pane,width=36);box.pack(side="left",fill="y")
        detail=tk.Text(pane,wrap="word");detail.pack(side="right",fill="both",expand=True)
        rows=[]
        def reload():
            rows[:]=connected.notes(backstage);box.delete(0,"end")
            for row in rows:box.insert("end",f"#{row['id']} · {row['topic']}")
            detail.delete("1.0","end")
        def display(_=None):
            if not box.curselection():return
            row=rows[box.curselection()[0]];detail.delete("1.0","end")
            detail.insert("1.0",f"{row['kind']} · {row['created']}\n\n"+row["note"]+"\n\n"+"\n".join(s["url"] for s in row["sources"]))
        def delete():
            if not box.curselection():return
            row=rows[box.curselection()[0]]
            if messagebox.askyesno("Delete note?",row["topic"],parent=win):
                connected.delete_note(backstage,row["id"]);reload()
        box.bind("<<ListboxSelect>>",display);reload()
        ttk.Button(win,text="Delete selected note",command=delete).pack(pady=6)
    def clear_chat():
        if busy:status.set("Wait for the current reply.");return
        if not messagebox.askyesno("New conversation","Clear this window's conversation? Saved memories stay intact.",parent=root):return
        con.clear();log.configure(state="normal");log.delete("1.0","end");log.configure(state="disabled")
        append("Alphonse","Fresh start, darling.")
    def open_memories():
        nonlocal memory_window
        if memory_window is not None and memory_window.winfo_exists():memory_window.lift();return
        win=tk.Toplevel(root);memory_window=win;win.title("Alphonse · Personal memories");win.configure(bg=BG);win.geometry("750x480");win.minsize(650,390)
        rows={}
        frame=tk.Frame(win,bg=BG);frame.pack(fill="both",expand=True,padx=15,pady=15)
        tree=ttk.Treeview(frame,columns=("kind","label","text"),show="headings",selectmode="browse")
        for key,label,width in (("kind","Type",95),("label","Memory",160),("text","Details",400)):
            tree.heading(key,text=label);tree.column(key,width=width,anchor="w")
        sb=ttk.Scrollbar(frame,orient="vertical",command=tree.yview);tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left",fill="both",expand=True);sb.pack(side="right",fill="y")
        def populate():
            tree.delete(*tree.get_children());rows.clear()
            for r in memories(backstage):
                rows[str(r["id"])]=r;tree.insert("","end",iid=str(r["id"]),values=(r["kind"],r["label"],r["text"]))
            refresh_count()
        def selected():
            choice=tree.selection();return rows.get(choice[0]) if choice else None
        def add():
            note=simpledialog.askstring("New memory","What should Alphonse remember?",parent=win)
            if note:
                try:remember(backstage,note);populate()
                except Exception as exc:messagebox.showerror("Memory",str(exc),parent=win)
        def revise():
            r=selected()
            if not r:return
            note=simpledialog.askstring("Edit memory","Memory text:",initialvalue=r["text"],parent=win)
            if note:
                try:edit(backstage,r["id"],note,label=note[:70]);populate()
                except Exception as exc:messagebox.showerror("Memory",str(exc),parent=win)
        def remove():
            r=selected()
            if not r:return
            if messagebox.askyesno("Forget memory",f"Forget {r['label']}?",parent=win):
                try:forget(backstage,str(r["id"]));populate()
                except Exception as exc:messagebox.showerror("Memory",str(exc),parent=win)
        controls=tk.Frame(win,bg=BG);controls.pack(fill="x",padx=15,pady=(0,15))
        for label,func in (("Add memory",add),("Edit selected",revise),("Forget selected",remove),("Refresh",populate)):
            ttk.Button(controls,text=label,command=func).pack(side="left",padx=(0,6))
        tree.bind("<Double-1>",lambda _:revise());populate()
    menubar=tk.Menu(root,tearoff=False)
    chatmenu=tk.Menu(menubar,tearoff=False);chatmenu.add_command(label="New conversation",command=clear_chat);chatmenu.add_separator()
    memmenu=tk.Menu(menubar,tearoff=False);memmenu.add_command(label="View / edit memories…",command=open_memories)
    def close():
        nonlocal closing
        if busy:status.set("Wait for the current local reply before closing.");return
        closing=True;animator.close();root.destroy()
    chatmenu.add_command(label="Focus message box",accelerator="Ctrl+L",command=entry.focus_set)
    chatmenu.add_command(label="Close Green Room",command=close)
    researchmenu=tk.Menu(menubar,tearoff=False)
    researchmenu.add_checkbutton(label="Enable internet (this session)",variable=internet,command=toggle_internet)
    researchmenu.add_command(label="Research a topic…",command=start_research)
    researchmenu.add_command(label="Review and save draft…",command=review_draft)
    researchmenu.add_separator();researchmenu.add_command(label="Teach a lesson…",command=teach)
    researchmenu.add_command(label="Open journal…",command=open_journal)
    menubar.add_cascade(label="Conversation",menu=chatmenu);menubar.add_cascade(label="Memories",menu=memmenu)
    menubar.add_cascade(label="Research",menu=researchmenu)
    technical=tk.Menu(menubar,tearoff=False)
    def technical_review(id):
        if busy:status.set("Wait for the current task.");return
        text="/review "+id;append("Mel",text);append("Alphonse",supervisor.respond(backstage,text))
        status.set("Technical review · no model call")
    def review_id():
        id=simpledialog.askstring("Saved run","Enter the run ID:",parent=root)
        if id:technical_review(id.strip())
    technical.add_command(label="Cowboy experiment evidence",command=lambda:technical_review("cowboy"))
    technical.add_command(label="Review a saved run…",command=review_id)
    menubar.add_cascade(label="Technical",menu=technical);root.configure(menu=menubar)
    root.protocol("WM_DELETE_WINDOW",close);refresh_count();root.after(80,poll);entry.focus_set();root.mainloop()

def main():
    p=argparse.ArgumentParser(description="Alphonse — standalone Green Room lounge")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[3]);a=p.parse_args()
    launch(a.root.resolve()/"backstage")
if __name__=="__main__":main()

# Alphonse natural chat v1
