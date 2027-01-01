"""Standalone Green Room lounge. All model work stays in the existing local chat path."""
from pathlib import Path
import argparse,queue,threading,sys,os,subprocess,webbrowser
from . import control_services as services
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog,filedialog
from . import config,memories,remember,edit,forget,set_config,THEMES,KINDS
from .bonbon_animation import Animator,command as animation_command
from . import bonbon_ui as bb
# BONBON_1_0
from . import connected,supervisor,control_empire as empire,web_research as web
from .research_viewer import Viewer
from . import credential_store,vision_tools as vision,workload_ui
from . import unified_art,render_panel
# Green Room Render 1.1
# Unified Green Room 1.0,academy_ui
from PIL import Image,ImageTk,ImageGrab
from io import BytesIO
BG=bb.BG; PANEL=bb.PANEL; CHAT=bb.CHAT; TEXT=bb.TEXT; GOLD=bb.GOLD
PINK=bb.PINK; MUTED=bb.MUTED; ACCENT=bb.ACCENT; DARK=bb.DARK
ASSET=Path(__file__).parent/"assets"/"alphonse-off-duty.png"

class LargeInputDialog(simpledialog.Dialog):
    def __init__(self, parent, title, prompt, initialvalue=""):
        self.prompt = prompt
        self.initialvalue = initialvalue or ""
        super().__init__(parent, title)

    def body(self, master):
        self.minsize(650, 170)

        tk.Label(
            master,
            text=self.prompt,
            font=("Segoe UI", 12),
            wraplength=600,
            justify="left"
        ).pack(anchor="w", pady=10)

        self.entry = tk.Text(
            master,
            width=70,
            height=6,
            font=("Segoe UI", 12),
            wrap="word"
        )
        self.entry.pack(fill="both", expand=True, padx=10, pady=10)
        self.entry.insert("1.0", self.initialvalue)

    def apply(self):
        self.result = self.entry.get("1.0", "end-1c").strip()


def large_askstring(title, prompt, parent=None, initialvalue=""):
    return LargeInputDialog(
        parent, title, prompt, initialvalue
    ).result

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
        reply=connected.fast_reply(self.backstage,self.brain,text,model,persona,__import__(__package__+".bloom",fromlist=["recall"]).recall(self.backstage,text,self.history),mode,emit)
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
    def empire_reply(self,text,persona,emit):
        answer=empire.reply(self.backstage,text,persona,self.history,emit)
        self.history=(self.history+[{"role":"user","content":text},{"role":"assistant","content":answer}])[-6:]
        return answer
    def clear(self):self.history=[]

def launch(backstage):
    backstage=Path(backstage).resolve()
    # Verify Green Room and read existing memory without loading a new model.
    config(backstage);con=Conversation(backstage)
    try:
        from tkinterdnd2 import TkinterDnD,DND_FILES
        root=TkinterDnD.Tk();drag_type=DND_FILES
    except (ImportError,RuntimeError,tk.TclError):
        root=tk.Tk();drag_type=None
    root.title("Bonbon · Alphonse");root.geometry(f"{min(1420,root.winfo_screenwidth()-30)}x{min(900,root.winfo_screenheight()-85)}");root.minsize(760,480);root.configure(bg=BG)
    root.grid_columnconfigure(0,minsize=190);root.grid_columnconfigure(1,weight=1,minsize=320);root.grid_columnconfigure(2,minsize=275);root.grid_rowconfigure(0,weight=1)
    archive=services.Archive(backstage);chat_id=None;replaying=False
    cloud_busy=False;cloud_key=os.environ.get("RUNPOD_API_KEY","");pod_id=""
    pod_status=tk.StringVar(value="RunPod · not checked");drive_state=tk.StringVar(value="Drive · not checked")
    sidebar=bb.panel(root,0,DARK,fit_height=True)
    tk.Label(sidebar,text="Bonbon",font=("Georgia",24,"bold"),bg=DARK,fg=ACCENT).pack(anchor="w",padx=14,pady=(13,3))
    nav=tk.Frame(sidebar,bg=DARK);nav.pack(fill="x",padx=10)
    recent=tk.Frame(sidebar,bg=DARK);recent.pack(fill="both",expand=True,padx=10,pady=10)
    try:root.tk.call("tk","scaling",max(1.0,float(root.tk.call("tk","scaling"))))
    except tk.TclError:pass
    bb.theme(root)
    status=tk.StringVar(value="Ready · local text chat")
    profile=tk.StringVar(value=config(backstage)["theme"])
    current_model=con.prefs.get("model",con.brain.MODELS[0])
    model=tk.StringVar(value=current_model)
    busy=False;closing=False;pending=queue.Queue();memory_window=None
    chat_mode=tk.StringVar(value="Fast CPU");internet=tk.BooleanVar(value=False)
    draft=None;stream_started=False
    viewer=Viewer();auto_watch=tk.BooleanVar(value=True)
    def watch():
        try:viewer.open()
        except Exception as exc:messagebox.showerror("Research viewer",str(exc),parent=root)
    try:saved_brave=credential_store.read()
    except (OSError,UnicodeError):saved_brave=""
    initial_brave=saved_brave or os.environ.get("BRAVE_SEARCH_API_KEY","")
    web_mode=tk.StringVar(value=web.OFF);provider=tk.StringVar(value="Brave API" if saved_brave else "Research indexes (free)");brave_key=tk.StringVar(value=initial_brave);google_key=tk.StringVar(value=os.environ.get("SERPAPI_API_KEY",""));research_cancel=threading.Event()
    brave_status=tk.StringVar(value="Saved in Windows Credential Manager" if saved_brave else "Loaded from environment · not saved here" if initial_brave else "No saved Brave key")
    brave_testing=False
    attachments=[];attachment_photos=[];chat_photos=[];image_cancel=threading.Event();image_job=False
    art=unified_art.ArtContext(root,status,lambda:busy or cloud_busy)
    render=render_panel.RenderPanel(root,backstage,art,lambda:busy or cloud_busy,sync_busy=lambda on:sync_busy(on),status=status,append=lambda w,t:append(w,t))
    try:approved=web.load_domains(backstage)
    except Exception:approved=[]
    portrait=bb.panel(root,2,PANEL,fit_height=True)
    portrait.grid_columnconfigure(0,weight=1)
    tk.Label(portrait,text="Your little raven",font=("Georgia",12,"italic"),fg=MUTED,bg=PANEL).grid(row=0,column=0,pady=(12,0))
    tk.Label(portrait,text="Al",font=("Georgia",22),fg=TEXT,bg=PANEL).grid(row=1,column=0)
    av=tk.Canvas(portrait,bg=PANEL,highlightthickness=0,width=240,height=265)
    av.grid(row=2,column=0,sticky="nsew",padx=5,pady=3)
    badge=tk.Label(portrait,text="OFF DUTY",bg=PANEL,fg=PINK,font=("Segoe UI",9,"bold"),wraplength=270)
    badge.grid(row=3,column=0,pady=2)
    animator=Animator(av,badge)
    antics=tk.Frame(portrait,bg=PANEL);antics.grid(row=4,column=0,sticky="ew",padx=10,pady=(3,4))
    antics.grid_columnconfigure(0,weight=1);antics.grid_columnconfigure(1,weight=1)
    def play_antics(mode):
        pause.set(False);animator.trigger(mode)
    anim_buttons=[("Dance","dance"),("Cherry shower","rain"),("Smoke break","smoke"),("Cheers","wine"),("Sparkles","bling"),("Surprise","surprise")]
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
    main=bb.panel(root,1,BG,minimum=465,fit_height=True)
    main.grid_columnconfigure(0,weight=1);main.grid_rowconfigure(1,weight=1,minsize=180);main.grid_rowconfigure(2,minsize=104)
    header=tk.Frame(main,bg=BG);header.grid(row=0,column=0,sticky="ew",pady=(0,8))
    tk.Label(header,text="Conversations",bg=BG,fg=TEXT,font=("Georgia",22)).pack(anchor="w")
    tk.Label(header,text="Model",fg=MUTED,bg=BG).pack(side="right",padx=(8,0))
    model_combo=ttk.Combobox(header,textvariable=model,values=list(con.brain.MODELS),state="readonly",width=15)
    model_combo.pack(side="right")
    # Compact mode selector on a separate row avoids shrinking the message composer.
    modebar=tk.Frame(main,bg=BG);modebar.grid(row=4,column=0,sticky="ew",pady=(3,0))
    tk.Label(modebar,text="Chat engine",bg=BG,fg=MUTED).pack(side="left")
    modecombo=ttk.Combobox(modebar,textvariable=chat_mode,values=connected.MODES+(empire.MODE,),state="readonly",width=22);modecombo.pack(side="left",padx=6)

    # Gemma 27B model selector
    local_models = tuple(con.brain.MODELS)
    model_combo.configure(values=local_models + ("gemma3:27b",))
    last_local = [model.get()]

    def select_model(event=None):
        if model.get() == "gemma3:27b":
            chat_mode.set(empire.MODE)
            status.set("Gemma 27B selected · RunPod GPU")
        else:
            last_local[0] = model.get()
            if chat_mode.get() == empire.MODE:
                chat_mode.set("Fast CPU")

    def sync_model(*args):
        if chat_mode.get() == empire.MODE:
            model.set("gemma3:27b")
        elif model.get() == "gemma3:27b":
            model.set(last_local[0])

    model_combo.bind("<<ComboboxSelected>>", select_model, add="+")
    chat_mode.trace_add("write", sync_model)
    # Gemma GUI connection update v1
    def use_gemma27():
        def connected27(message):
            chat_mode.set(empire.MODE)
            status.set(message)
        cloud_task("Checking existing Gemma 27B tunnel…", empire.probe, connected27)
    ttk.Button(modebar,text="Use Gemma 27B",command=use_gemma27).pack(side="left",padx=4)
    tk.Label(modebar,text="Home / Empire",bg=BG,fg=MUTED).pack(side="right")
    log_frame=tk.Frame(main,bg=CHAT,highlightthickness=1,highlightbackground="#4e3447")
    log_frame.grid(row=1,column=0,sticky="nsew")
    log=tk.Text(log_frame,height=1,width=1,wrap="word",bg=CHAT,fg="#2e1630",relief="flat",borderwidth=0,padx=18,pady=16,
                font=("Segoe UI",11),spacing1=3,spacing3=4,cursor="arrow",state="disabled")
    scroll=ttk.Scrollbar(log_frame,orient="vertical",command=log.yview);log.configure(yscrollcommand=scroll.set)
    log.pack(side="left",fill="both",expand=True);scroll.pack(side="right",fill="y")
    log.tag_configure("al_name",foreground="#7e1450",font=("Segoe UI",11,"bold"),spacing1=12)
    log.tag_configure("mel_name",foreground="#c00062",font=("Segoe UI",11,"bold"),spacing1=12)
    log.tag_configure("body",foreground="#2e1630",spacing3=9)
    log.tag_configure("error",foreground="#a30d3c",spacing3=10)
    def append(who,text):
        if not replaying and chat_id is not None:
            archive.add(chat_id,who,text)
        log.configure(state="normal");log.insert("end",who+"\n","mel_name" if who=="Mel" else "al_name")
        log.insert("end",text+"\n","error" if who=="Status" else "body");log.configure(state="disabled");log.see("end")

    compose=tk.Frame(main,bg=BG);compose.grid(row=2,column=0,sticky="ew",pady=(8,0))
    compose.grid_columnconfigure(0,weight=1)
    tk.Label(compose,text="Type a message to Alphonse",bg=BG,fg=PINK,font=("Segoe UI",11,"bold")).grid(row=0,column=0,columnspan=2,sticky="w",pady=(0,3))
    entry=tk.Text(compose,height=3,width=1,wrap="word",bg="#f9eaf2",fg="#251a26",insertbackground="#a44475",font=("Segoe UI",11),
                  relief="flat",borderwidth=0,padx=11,pady=9,undo=True,highlightthickness=1,highlightbackground="#644559")
    entry.grid(row=1,column=0,sticky="nsew")
    imagebar=tk.Frame(compose,bg=BG);imagebar.grid(row=2,column=0,columnspan=2,sticky="ew",pady=(5,0))
    image_strip=tk.Frame(compose,bg=PANEL)
    image_strip.grid(row=3,column=0,columnspan=2,sticky="ew",pady=3);image_strip.grid_remove()
    attach_status=tk.StringVar(value="Drop images here" if drag_type else "Attach images · drag and drop optional")
    def thumbnail(item,size=(84,62)):
        im=Image.open(BytesIO(item.jpeg));im.thumbnail(size);return ImageTk.PhotoImage(im,master=root)
    def refresh_attachments():
        for child in image_strip.winfo_children():child.destroy()
        attachment_photos.clear()
        if not attachments:image_strip.grid_remove();attach_status.set("Drop images here" if drag_type else "Attach images");return
        image_strip.grid()
        attach_status.set(f"{len(attachments)} attached · local Gemma 4B")
        for i,item in enumerate(attachments):
            ph=thumbnail(item);attachment_photos.append(ph)
            cell=tk.Frame(image_strip,bg=PANEL);cell.pack(side="left",padx=4,pady=3)
            tk.Label(cell,image=ph,bg=PANEL).pack()
            ttk.Button(cell,text=f"Remove {i+1}",command=lambda n=i:remove_attachment(n)).pack()
        tk.Label(image_strip,text="Stays attached for follow-ups. Clear when done.",fg=MUTED,bg=PANEL,wraplength=180,justify="left").pack(side="left",padx=8)
    def remove_attachment(n):
        if busy or cloud_busy:return
        if n<len(attachments):attachments.pop(n);refresh_attachments()
    def clear_attachments():
        if busy or cloud_busy:return
        attachments.clear();refresh_attachments()
    def add_paths(paths):
        if busy or cloud_busy:return
        for path in paths:
            if len(attachments)>=vision.MAX_IMAGES:status.set("Maximum three images per message.");break
            try:attachments.append(vision.load_image(path))
            except Exception as exc:messagebox.showerror("Attach image",str(exc),parent=root)
        refresh_attachments()
    def choose_images():
        if busy or cloud_busy:return
        paths=filedialog.askopenfilenames(parent=root,title="Choose images for Alphonse",filetypes=[("Images","*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff *.gif"),("All files","*.*")])
        if paths:add_paths(paths)
    def paste_image(event=None):
        if busy or cloud_busy:return "break" if event else None
        try:item=ImageGrab.grabclipboard()
        except Exception:item=None
        if isinstance(item,Image.Image):
            if len(attachments)>=vision.MAX_IMAGES:status.set("Maximum three images per message.")
            else:
                try:attachments.append(vision.encode_image(item));refresh_attachments()
                except Exception as exc:messagebox.showerror("Paste image",str(exc),parent=root)
            return "break"
        if isinstance(item,list) and item and all(Path(x).suffix.lower() in (".png",".jpg",".jpeg",".webp",".bmp",".tif",".tiff",".gif") for x in item):
            add_paths(item);return "break"
        if event is None:status.set("Clipboard has no image. Copy an image or use Attach.")
        return None
    def drop_images(event):
        add_paths(root.tk.splitlist(event.data));return "break"
    if drag_type:
        for widget in (entry,log,imagebar):
            widget.drop_target_register(drag_type);widget.dnd_bind("<<Drop>>",drop_images)
    entry.bind("<Control-v>",paste_image);entry.bind("<Control-V>",paste_image)
    tk.Label(imagebar,textvariable=attach_status,bg=BG,fg=MUTED).pack(side="left",padx=(0,5))
    for label,fn in (("Add photo",choose_images),("Paste image",paste_image),("Find similar",lambda:start_image_search()),("Clear",clear_attachments)):
        ttk.Button(imagebar,text=label,command=fn).pack(side="left",padx=2)
    def attach_art():
        if busy or cloud_busy:return
        if attachments and not messagebox.askyesno("Attach artwork","Replace ordinary image attachments with the artwork review context?",parent=root):return
        clear_attachments();art.attach()
    artbar=ttk.Frame(compose);artbar.grid(row=4,column=0,columnspan=2,sticky="ew",pady=3)
    ttk.Button(artbar,text="Attach artwork / region",command=attach_art).pack(side="left",padx=2)
    ttk.Button(artbar,text="Remember correction",command=art.teach).pack(side="left",padx=2)
    ttk.Button(artbar,text="Clear artwork",command=lambda:art.clear() if not busy and not cloud_busy else None).pack(side="left",padx=2)
    ttk.Label(compose,textvariable=art.label).grid(row=5,column=0,columnspan=2,sticky="w")
    def review_chat(text,draft=False):
        nonlocal image_job
        if not text:text="Critique the artwork and propose one controlled correction."
        if len(text)>2500:status.set("Keep artwork questions within 2500 characters.");return
        port=11435 if chat_mode.get()==empire.MODE else 11434
        chosen=empire.MODEL if port==11435 else "gemma3:4b"
        if not messagebox.askyesno("Review artwork",f"Send reduced artwork previews, recent completed conversation turns and relevant artist lessons to {chosen} via "+("the existing RunPod tunnel (billed while running)" if port==11435 else "local Ollama")+"? No GPU starts automatically.",parent=root):return
        history=archive.history(chat_id)
        art.latest=text;entry.delete("1.0","end");append("Mel",text)
        append("Status","Artwork review · "+("original, raw FLUX, proof" if "raw" in art.paths else "original and proof; raw unavailable"))
        refresh_chats();sync_busy(True);image_job=True;status.set("Alphonse is reviewing artwork…")
        def worker():
            try:pending.put(("art_done",(text,art.answer(port,chosen,history,text),draft)))
            except Exception as exc:pending.put(("vision_error",str(exc)))
        threading.Thread(target=worker,daemon=False).start()
    def generate_stencil():
        if busy or cloud_busy:return
        render.open()
    def draft_and_generate():
        if busy or cloud_busy:return
        if not art.paths:
            messagebox.showinfo("Draft a revision","Attach the original photo and matching stencil first. For a fresh engraving use Generate stencil.",parent=root);return
        review_chat("Use the source, prior feedback and any raw artwork to write ONLY a compact artist instruction for one new Icon candidate, no more than 600 characters. Keep original identity, composition and source-relative material tones. Light straw and denim should remain predominantly white with selective structural contours. If there is no clear defect requiring FLUX, say so, rather than invent a control. Do not include settings, commands, threshold values, invented features, or analysis. I will approve the draft before generation.",draft=True)
    genbar=ttk.Frame(compose);genbar.grid(row=6,column=0,columnspan=2,sticky="ew",pady=3)
    ttk.Button(genbar,text="Generate stencil",command=generate_stencil).pack(side="left",padx=2)
    ttk.Button(genbar,text="Al proposes revision",command=draft_and_generate).pack(side="left",padx=2)
    def show_sent_images(images):
        log.configure(state="normal")
        for item in images:
            ph=thumbnail(item,(140,100));chat_photos.append(ph);log.image_create("end",image=ph,padx=5,pady=3)
        log.insert("end","\n");log.configure(state="disabled");log.see("end")
    def vision_chat(text):
        nonlocal image_job
        images=tuple(attachments);image_cancel.clear();image_job=True
        entry.delete("1.0","end");append("Mel",text+f" [Attached images: {len(images)}]");show_sent_images(images);refresh_chats()
        sync_busy(True);status.set("Al is looking · local Gemma 4B")
        def worker():
            try:
                answer=vision.analyze(backstage,con.brain,images,text,image_cancel)
                con.history=(con.history+[{"role":"user","content":text+" [Local image attachments]"},{"role":"assistant","content":answer}])[-6:]
                pending.put(("vision_done",answer))
            except Exception as exc:pending.put(("vision_error",str(exc)))
        threading.Thread(target=worker,daemon=False).start()
    def start_image_search(text=None):
        nonlocal image_job
        if busy or cloud_busy:return False
        if not attachments:messagebox.showinfo("Find similar images","Attach a reference image first.",parent=root);return False
        if web_mode.get()==web.OFF:
            messagebox.showinfo("Internet off","Enable Open web or Approved websites in Research settings first.",parent=root);return False
        try:key=web.normalized_brave_key(brave_key.get())
        except web.SearchBlocked as exc:messagebox.showerror("Brave key",str(exc),parent=root);return False
        images=tuple(attachments);request=text or entry.get("1.0","end-1c").strip() or "Find images similar to this reference."
        mode=web_mode.get();sites=tuple(approved);image_cancel.clear();image_job=True
        entry.delete("1.0","end");append("Mel",request+f" [Reference images: {len(images)}]");show_sent_images(images);refresh_chats();sync_busy(True)
        status.set("Gemma is describing the reference locally…")
        def worker():
            try:
                query=vision.analyze(backstage,con.brain,images,request,image_cancel,search=True)
                pending.put(("image_query",(query,mode,sites,key)))
            except Exception as exc:pending.put(("vision_error",str(exc)))
        threading.Thread(target=worker,daemon=False).start();return True
    def show_image_gallery(query,results):
        win=tk.Toplevel(root);win.title("Alphonse · Image research");win.geometry("820x630");win.configure(bg=BG)
        tk.Label(win,text="Image research",bg=BG,fg=GOLD,font=("Georgia",20,"bold")).pack(anchor="w",padx=15,pady=(12,4))
        tk.Label(win,text=query,bg=BG,fg=TEXT,wraplength=760).pack(anchor="w",padx=15)
        tk.Label(win,text="Brave results based on Gemma’s description, not pixel matching. Open source pages to check relevance and rights.",bg=BG,fg=MUTED,wraplength=760).pack(anchor="w",padx=15,pady=5)
        holder=tk.Frame(win,bg=BG);holder.pack(fill="both",expand=True,padx=10,pady=4)
        canvas=tk.Canvas(holder,bg=BG,highlightthickness=0);scroll=ttk.Scrollbar(holder,orient="vertical",command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y");canvas.pack(side="left",fill="both",expand=True)
        grid=tk.Frame(canvas,bg=BG);window=canvas.create_window((0,0),window=grid,anchor="nw")
        grid.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(window,width=e.width))
        win.photos=[]
        for i,r in enumerate(results):
            cell=tk.Frame(grid,bg=PANEL,padx=8,pady=8);cell.grid(row=i//3,column=i%3,sticky="nsew",padx=4,pady=4)
            grid.columnconfigure(i%3,weight=1)
            if r["thumbnail"]:
                try:
                    ph=ImageTk.PhotoImage(Image.open(BytesIO(r["thumbnail"])),master=win);win.photos.append(ph);tk.Label(cell,image=ph,bg=PANEL).pack()
                except Exception:pass
            tk.Label(cell,text=r["title"],bg=PANEL,fg=TEXT,wraplength=225,justify="left").pack(fill="x")
            tk.Label(cell,text=r["source"],bg=PANEL,fg=MUTED,wraplength=225).pack(fill="x")
            ttk.Button(cell,text="Open source",command=lambda url=r["url"]:webbrowser.open(url,new=2)).pack(fill="x",pady=3)
        if not results:tk.Label(grid,text="No permitted images returned. Try a different phrase or approved domains.",bg=BG,fg=TEXT).pack(pady=20)
    def sync_busy(active):
        nonlocal busy,stream_started
        busy=active
        if active:bonbon_progress.start(12)
        else:bonbon_progress.stop()
        if active:stream_started=False
        modecombo.configure(state="disabled" if busy else "readonly")
        send.configure(state="disabled" if busy else "normal")
        model_combo.configure(state="disabled" if busy else "readonly")
        theme_combo.configure(state="disabled" if busy else "readonly")
        badge.configure(text="THINKING…" if busy else "OFF DUTY")
    def submit():
        if busy or cloud_busy:return
        text=entry.get("1.0","end-1c").strip()
        if art.paths and not text.lower().startswith(("/research ","research:")):
            if attachments:
                status.set("Clear ordinary image attachments or clear artwork before sending.");return
            review_chat(text);return
        if attachments:
            if len(text)>1800:status.set("Please keep each message to 1,800 characters.");return
            if vision.is_image_search(text):start_image_search(text)
            else:vision_chat(text or "Describe and analyze these images.")
            return
        if not text:return
        if text.lower().startswith("/study "):
            if open_exploration(text[7:].strip()):entry.delete("1.0","end")
            return
        if text.lower().startswith(("/research ","research:")):
            mission=text.split(" ",1)[1] if text.lower().startswith("/research ") else text.split(":",1)[1]
            if start_research(mission.strip()):entry.delete("1.0","end")
            return
        effect=animation_command(text)
        if effect:
            entry.delete("1.0","end");append("Mel",text);pause.set(False);animator.trigger(effect);append("Alphonse","As you wish, darling.");refresh_chats();return
        if len(text)>1800:status.set("Please keep each message to 1,800 characters.");return
        if chat_mode.get()==empire.MODE and not messagebox.askyesno("Use Empire GPU?",
                "Send this message, recent chat, relevant personal memories and approved journal notes to your running Pod via local SSH tunnel? RunPod charges while running, even when idle. No files or photos uploaded by this action.",parent=root):return
        entry.delete("1.0","end");append("Mel",text);refresh_chats();sync_busy(True)
        status.set("Alphonse is thinking · Empire GPU" if chat_mode.get()==empire.MODE else "Alphonse is thinking · local model")
        chosen=model.get();persona=con.prefs.get("persona","Art Director");mode=chat_mode.get()
        def worker():
            try:
                if mode==empire.MODE:answer=con.empire_reply(text,persona,lambda piece:pending.put(("chunk",piece)))
                elif mode=="Director (original)":answer=con.reply(text,chosen,persona)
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
    bonbon_progress=ttk.Progressbar(main,mode="indeterminate");bonbon_progress.grid(row=5,column=0,sticky="ew",pady=(2,4))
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
        nonlocal draft,brave_testing,image_job
        try:
            for _ in range(100):
                event,value=pending.get_nowait()
                if event=="chunk":chunk(value);status.set("Alphonse is typing…")
                elif event=="done":
                    end_stream()
                    if not stream_started:append("Alphonse",value)
                    else:archive.add(chat_id,"Alphonse",value)
                    refresh_chats()
                    sync_busy(False);status.set("Empire reply finished · Pod still billed until stopped" if chat_mode.get()==empire.MODE else "Ready · local text chat");refresh_count()
                elif event=="art_done":
                    image_job=False;question,result,was_draft=value
                    answer=result["answer"];append("Alphonse",answer)
                    con.history=(con.history+[{"role":"user","content":question},{"role":"assistant","content":answer}])[-6:]
                    sync_busy(False);status.set("Review complete · "+str(len(result["lesson_ids"]))+" remembered lessons considered");refresh_chats()
                    if was_draft:render.open(answer)
                elif event=="vision_done":
                    image_job=False;append("Alphonse",value);sync_busy(False);status.set("Local image interpretation complete");refresh_chats()
                elif event=="vision_error":
                    image_job=False;append("Status",value);sync_busy(False);status.set("Image task stopped or failed")
                elif event=="image_query":
                    proposed,mode,sites,key=value
                    if image_cancel.is_set():image_job=False;sync_busy(False);continue
                    q=large_askstring("Approve public image search","Only these search words will be sent to Brave. Edit to remove private details. Brave may charge for one request; result thumbnails come from its image proxy.",initialvalue=proposed[:300],parent=root)
                    if not q:image_job=False;sync_busy(False);status.set("Image search cancelled");continue
                    try:q=vision.validate_query(q)
                    except ValueError as exc:image_job=False;sync_busy(False);status.set(str(exc));continue
                    status.set("Searching Brave images…")
                    def search_worker(q=q,mode=mode,sites=sites,key=key):
                        try:
                            rows=vision.image_search(q,mode,sites,key,image_cancel,lambda x:pending.put(("research_progress",x)))
                            pending.put(("image_results",(q,rows)))
                        except Exception as exc:pending.put(("vision_error",str(exc)))
                    threading.Thread(target=search_worker,daemon=False).start()
                elif event=="image_results":
                    image_job=False;q,rows=value
                    sync_busy(False);status.set(f"{len(rows)} image results")
                    append("Alphonse",f"Brave returned {len(rows)} image results for: {q}.\n"+"\n".join(r["title"]+" — "+r["url"] for r in rows));refresh_chats()
                    show_image_gallery(q,rows)
                elif event=="brave_test":
                    brave_testing=False;brave_status.set(value);status.set(value)
                elif event=="research_progress":status.set(value);append("Research activity",value)
                elif event=="research_audit":append("Research activity",value)
                elif event=="research_done":
                    topic,sources,answer=value
                    end_stream()
                    if not stream_started:append("Alphonse",answer)
                    else:archive.add(chat_id,"Alphonse",answer)
                    append("Sources","\n".join(f"{i}. {r['title']} — {r['url']}" for i,r in enumerate(sources,1)))
                    draft=(topic,answer,sources)
                    sync_busy(False);status.set("Draft ready · Research → Review and save draft");refresh_chats()
                elif event=="error":
                    end_stream();append("Status",value);sync_busy(False);status.set("Task failed; no research note saved.")
        except queue.Empty:pass
        except Exception as exc:sync_busy(False);status.set(str(exc))
        if not closing:root.after(60,poll)
    def set_web_mode(mode):
        if busy or cloud_busy:
            status.set("Stop or finish current task first.");return False
        if mode!=web.OFF:
            description=("Any public HTTPS website is permitted; no domain allowlist." if mode==web.OPEN else "Only listed public domains and their subdomains can be opened.")
            if not messagebox.askyesno("Enable "+mode+"?",description+" Al may choose his own search queries and links for an explicit public research task. Search provider receives queries. No private accounts, scripts or form submissions. Resets to Offline on close.",parent=root):
                return False
        web_mode.set(mode);internet.set(mode!=web.OFF);status.set("Internet: "+mode);return True
    def toggle_internet():
        previous=web_mode.get()
        if not set_web_mode(web.APPROVED if internet.get() else web.OFF):internet.set(previous!=web.OFF)
    def stop_research():
        if exploration_window is not None and exploration_window.active:exploration_window.stop_study();return
        research_cancel.set();image_cancel.set();viewer.submit("stop");status.set("Stopping research · cancelling active request…")
    def start_research(topic=None):
        nonlocal draft
        if busy or cloud_busy:status.set("Wait for the current task.");return False
        if web_mode.get()==web.OFF:
            messagebox.showinfo("Internet off","Research → choose Approved websites or Open web.",parent=root);return False
        if draft and not messagebox.askyesno("Replace unsaved draft?","Starting a new research task discards the previous unsaved draft.",parent=root):return False
        if topic is None:topic=large_askstring("Give Al a research mission","Enter a public topic or HTTPS URL:",parent=root)
        if not topic:return False
        from . import exploration as visual_exploration
        # ALPHONSE_EXPLORATION_2
        if visual_exploration.mission_urls(topic):
            return open_exploration(topic)
        if __import__("re").search(r"https?://",topic,__import__("re").I):
            messagebox.showerror("Study Website","Enter a valid public HTTPS URL; private or credential-bearing links are not supported.",parent=root)
            return False
        try:topic=connected.clean(topic, max(200, len(topic)))
        except ValueError as exc:messagebox.showerror("Research",str(exc),parent=root);return False
        mode=web_mode.get();engine=chat_mode.get();chosen=model.get();sites=tuple(approved);search_provider=provider.get();key=brave_key.get();gkey=google_key.get()
        if search_provider=="Brave API" and not key.strip():
            messagebox.showerror("Research","Enter your Brave Search API key or choose Research indexes (free).",parent=root);return False
        if search_provider=="Google (SerpApi)" and not gkey.strip():
            messagebox.showerror("Research","Enter your SerpApi key for Google results or choose Research indexes (free).",parent=root);return False
        extra=" Public topic and excerpts go to your already-running Empire Pod." if engine==empire.MODE else " Research reasoning stays local."
        if search_provider in ("Brave API","Google (SerpApi)"):extra+=" Search API usage may incur charges under your plan."
        if not messagebox.askyesno("Let Al research independently?",f"{topic}\n\nMode: {mode}; search: {search_provider}. Al can choose up to 5 local or 8 Empire search/open actions and read up to 6 pages. No chat history, files or memories sent to websites."+extra,parent=root):return False
        research_cancel.clear();draft=None;append("Mel","Research: "+topic);sync_busy(True);status.set("Al is planning research…")
        viewer.begin(research_cancel,topic,mode,search_provider,8 if engine==empire.MODE else 5)
        if auto_watch.get():watch()
        def progress(line):
            viewer.event(line);pending.put(("research_progress",line))
        def call(system,task,planning):
            if research_cancel.is_set():raise web.Stopped("Research stopped.")
            opts={"num_ctx":4096 if engine!=empire.MODE else 8192,"num_predict":96 if planning else 600,"temperature":0.1 if planning else 0.4}
            if engine!=empire.MODE and engine!="Fast GPU":opts["num_gpu"]=0
            body={"model":empire.MODEL if engine==empire.MODE else chosen,"messages":[{"role":"system","content":system},{"role":"user","content":task}],"stream":True,"keep_alive":"2m","options":opts}
            if planning:body["format"]="json"
            if chosen=="qwen3:8b" and engine!=empire.MODE:body["think"]=False
            def check_cancel(_):
                if research_cancel.is_set():raise web.Stopped("Research stopped.")
            if engine==empire.MODE:return web.model_stream(empire.PORT,body,research_cancel,planning)
            with con.brain.job_guard(backstage):
                if chosen not in con.brain.available_models():raise RuntimeError("Selected local model is not installed.")
                return web.model_stream(11434,body,research_cancel,planning)
        def worker():
            try:
                sources,answer,audit=web.explore(topic,mode,sites,call,research_cancel,progress,provider=search_provider,brave_key=key,google_key=gkey,max_actions=8 if engine==empire.MODE else 5,viewer=viewer)
                viewer.finish("Research complete · review draft in Green Room.")
                pending.put(("research_audit","\n".join(audit)))
                pending.put(("research_done",(topic,sources,answer)))
            except Exception as exc:
                viewer.finish("Research stopped." if research_cancel.is_set() else "Research failed: "+str(exc)[:200]);pending.put(("error",str(exc)))
        threading.Thread(target=worker,daemon=False).start();return True
    def review_draft():
        nonlocal draft
        if busy:status.set("Wait for the current task.");return
        if not draft:messagebox.showinfo("No draft","Research a topic first.",parent=root);return
        topic,answer,sources=draft
        win=tk.Toplevel(root);win.title("Review research before saving");win.geometry("740x520")
        tk.Label(win,text=topic,wraplength=650).pack(pady=6)
        note=tk.Text(win,wrap="word",height=10);note.pack(fill="both",expand=True,padx=12);note.insert("1.0",answer)
        tk.Label(win,text="Unverified web sources; check and edit the draft before saving.",wraplength=690).pack(pady=4)
        src=tk.Text(win,height=9,wrap="word");src.pack(fill="x",padx=12)
        src.insert("1.0","\n\n".join(f"{r['title']} — {r['url']}\n{r['extract']}" for r in sources));src.configure(state="disabled")
        def save():
            nonlocal draft
            try:
                id=web.save_note(backstage,topic,note.get("1.0","end-1c"),sources)
                if draft and draft[0]==topic and draft[1]==answer:draft=None
                status.set(f"Research note #{id} saved.");win.destroy()
            except Exception as exc:messagebox.showerror("Research",str(exc),parent=win)
        ttk.Button(win,text="Approve and save",command=save).pack(pady=8)
    def teach():
        if busy or cloud_busy:status.set("Wait for the current task.");return
        topic=large_askstring("Teach Alphonse","Lesson topic:",parent=root)
        if not topic:return
        lesson=large_askstring("Teach Alphonse","What should Al remember about this topic?",parent=root)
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
    search_var=tk.StringVar()
    tk.Label(recent,text="YOUR CHAT HISTORY",bg=DARK,fg=GOLD,font=("Segoe UI",9,"bold")).pack(anchor="w")
    ttk.Entry(recent,textvariable=search_var).pack(fill="x",pady=6)
    chatlist=tk.Frame(recent,bg=DARK);chatlist.pack(fill="both",expand=True)
    chats=tk.Listbox(chatlist,height=7,bg=CHAT,fg=TEXT,selectbackground=ACCENT,selectforeground="white",relief="flat",exportselection=False)
    chats.pack(side="left",fill="both",expand=True)
    chat_scroll=ttk.Scrollbar(chatlist,command=chats.yview);chat_scroll.pack(side="right",fill="y");chats.configure(yscrollcommand=chat_scroll.set)
    rows=[]
    def refresh_chats(*_):
        rows[:]=archive.list(search_var.get());chats.delete(0,"end")
        for i,title in rows:chats.insert("end",title)
        for n,(i,title) in enumerate(rows):
            if i==chat_id:chats.selection_set(n)
    def load_chat(i):
        nonlocal chat_id,replaying
        if busy or cloud_busy:return
        art.clear();chat_id=i;con.history=archive.history(i);attachments.clear();refresh_attachments();chat_photos.clear()
        log.configure(state="normal");log.delete("1.0","end");log.configure(state="disabled")
        replaying=True
        try:
            for who,body in archive.messages(i):append(who,body)
        finally:replaying=False
        refresh_chats()
    def clear_chat():
        if busy or cloud_busy:return
        search_var.set("");load_chat(archive.new());append("Alphonse","Fresh start, darling.");entry.focus_set()
    def selected_chat(_=None):
        if chats.curselection():load_chat(rows[chats.curselection()[0]][0])
    def rename_chat():
        if busy or cloud_busy:return
        title=large_askstring("Rename conversation","New title:",parent=root)
        if title and title.strip():archive.rename(chat_id,title);refresh_chats()
    def delete_chat():
        if busy or cloud_busy:return
        if messagebox.askyesno("Delete local transcript?","This removes this chat locally, not personal memories or existing Drive backups.",parent=root):
            archive.delete(chat_id);clear_chat()
    def export_chat():
        if busy:return
        path=filedialog.asksaveasfilename(parent=root,defaultextension=".txt",filetypes=[("Text","*.txt")])
        if path:archive.export(chat_id,path);status.set("Conversation exported.")
    search_var.trace_add("write",refresh_chats);chats.bind("<<ListboxSelect>>",selected_chat)
    for label,fn in (("Rename",rename_chat),("Export",export_chat),("Delete",delete_chat)):
        ttk.Button(recent,text=label,command=fn).pack(fill="x",pady=2)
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
            note=large_askstring("New memory","What should Alphonse remember?",parent=win)
            if note:
                try:remember(backstage,note);populate()
                except Exception as exc:messagebox.showerror("Memory",str(exc),parent=win)
        def revise():
            r=selected()
            if not r:return
            note=large_askstring("Edit memory","Memory text:",initialvalue=r["text"],parent=win)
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
        if busy or cloud_busy:status.set("Wait for the current task before closing.");return
        if messagebox.askyesno("Close control center?","Closing does not stop a rented Pod. Close this window?",parent=root) is False:return
        closing=True;viewer.close();animator.close();root.destroy()
    chatmenu.add_command(label="Focus message box",accelerator="Ctrl+L",command=entry.focus_set)
    chatmenu.add_command(label="Close Green Room",command=close)
    researchmenu=tk.Menu(menubar,tearoff=False)
    researchmenu.add_command(label="Internet settings / approved websites…",command=lambda:research_panel())
    researchmenu.add_command(label="Go offline",command=lambda:set_web_mode(web.OFF))
    researchmenu.add_command(label="Stop research",command=stop_research)
    # ALPHONSE_EXPLORATION_1
    exploration_window=None
    def open_exploration(initial=""):
        nonlocal exploration_window
        from . import exploration_ui
        if exploration_window is not None and exploration_window.win.winfo_exists():
            exploration_window.win.lift()
            if initial and not exploration_window.active:
                urls=exploration_ui.ex.mission_urls(initial)
                if urls:exploration_window.url.set(urls[0])
                exploration_window.task.delete("1.0","end")
                exploration_window.task.insert("1.0",initial)
            return True
        if busy or cloud_busy:
            status.set("Wait for the current task first.");return False
        exploration_window=exploration_ui.Panel(root,backstage,con.brain,web_mode.get,lambda:tuple(approved),research_panel,lambda:busy or cloud_busy,sync_busy,initial)
        return True
    researchmenu.add_command(label="Study Website · watch Alphonse browse…",command=open_exploration)
    menubar.add_command(label="Study Website",command=open_exploration)
    researchmenu.add_command(label="Research a topic…",command=start_research)
    researchmenu.add_command(label="Watch Al browse…",command=watch)
    researchmenu.add_command(label="Find similar images…",command=start_image_search)
    researchmenu.add_checkbutton(label="Open viewer on research",variable=auto_watch)
    researchmenu.add_command(label="Review and save draft…",command=review_draft)
    researchmenu.add_separator();researchmenu.add_command(label="Teach a lesson…",command=teach)
    researchmenu.add_command(label="Open journal…",command=open_journal)
    menubar.add_cascade(label="Conversation",menu=chatmenu);menubar.add_cascade(label="Memories",menu=memmenu)
    artworkmenu=tk.Menu(menubar,tearoff=False)
    artworkmenu.add_command(label="Attach original / raw / proof…",command=attach_art)
    artworkmenu.add_command(label="Generate stencil…",command=generate_stencil)
    artworkmenu.add_command(label="Al proposes revision…",command=draft_and_generate)
    artworkmenu.add_command(label="Remember correction…",command=art.teach)
    artworkmenu.add_command(label="Record feedback…",command=art.feedback)
    artworkmenu.add_command(label="Artistic memory…",command=art.show_lessons)
    def import_old_chats():
        if busy or cloud_busy:return
        try:
            n,skipped=unified_art.import_transcripts(archive);refresh_chats()
            status.set(f"Imported {n} stencil conversations; {skipped} invalid files skipped.")
        except Exception as exc:messagebox.showerror("Import stencil conversations",str(exc),parent=root)
    artworkmenu.add_command(label="Import old stencil chats",command=import_old_chats)
    menubar.add_cascade(label="Artwork",menu=artworkmenu)
    menubar.add_cascade(label="Research",menu=researchmenu)
    technical=tk.Menu(menubar,tearoff=False)
    def technical_review(id):
        if busy or cloud_busy:status.set("Wait for the current task.");return
        text="/review "+id;append("Mel",text);append("Alphonse",supervisor.respond(backstage,text))
        status.set("Technical review · no model call");refresh_chats()
    def review_id():
        id=large_askstring("Saved run","Enter the run ID:",parent=root)
        if id:technical_review(id.strip())
    technical.add_command(label="Cowboy experiment evidence",command=lambda:technical_review("cowboy"))
    technical.add_command(label="Review a saved run…",command=review_id)
    menubar.add_cascade(label="Technical",menu=technical);root.configure(menu=menubar)
    # Single asynchronous cloud task, never started automatically.
    cloud_queue=queue.Queue()
    def cloud_task(label,fn,done):
        nonlocal cloud_busy
        if busy or cloud_busy:status.set("Wait for the current task.");return
        cloud_busy=True;status.set(label);send.configure(state="disabled")
        def work():
            try:cloud_queue.put((done,fn(),None))
            except Exception as exc:cloud_queue.put((done,None,str(exc)))
        threading.Thread(target=work,daemon=False).start()
    def cloud_poll():
        nonlocal cloud_busy
        try:
            done,value,error=cloud_queue.get_nowait();cloud_busy=False;send.configure(state="normal")
            if error:status.set(error);messagebox.showerror("Control center",error,parent=root)
            else:
                status.set("Task complete.")
                try:done(value)
                except Exception as exc:status.set(str(exc))
        except queue.Empty:pass
        if not closing:root.after(100,cloud_poll)
    def popup(title,description):
        return bb.popup(root,title,description)
    def btn(parent,label,fn):
        return ttk.Button(parent,text=label,command=fn)
    def research_panel():
        nonlocal approved,brave_testing
        w=popup("Alphonse · Web access","Choose how Al researches. Open web removes the domain allowlist; public web remains read-only. Research only runs on a mission you start.")
        w.geometry(f"680x{min(870,w.winfo_screenheight()-100)}")
        ttk.Button(w,text="Watch Al browse",command=watch).pack(fill="x",padx=16,pady=3)
        ttk.Checkbutton(w,text="Open viewer automatically on research",variable=auto_watch).pack(anchor="w",padx=16)
        tk.Label(w,text="Internet permissions",bg=BG,fg=GOLD,font=("Segoe UI",11,"bold")).pack(anchor="w",padx=16)
        for name in web.MODES:
            ttk.Button(w,text=name,command=lambda m=name:set_web_mode(m)).pack(fill="x",padx=16,pady=2)
        tk.Label(w,textvariable=web_mode,bg=BG,fg=PINK).pack(anchor="w",padx=16)
        tk.Label(w,text="Search engine",bg=BG,fg=GOLD).pack(anchor="w",padx=16)
        ttk.Combobox(w,textvariable=provider,values=("Research indexes (free)","Google (SerpApi)","Brave API"),state="readonly").pack(fill="x",padx=16)
        tk.Label(w,text="Brave Search API key · may bill your plan",bg=BG,fg=MUTED).pack(anchor="w",padx=16)
        secret=ttk.Entry(w,textvariable=brave_key,show="•")
        secret.pack(fill="x",padx=16)
        def paste_brave():
            try:brave_key.set(w.clipboard_get().strip());secret.focus_set();secret.icursor("end")
            except tk.TclError:messagebox.showinfo("Paste","Clipboard does not contain text.",parent=w)
        def save_brave():
            try:
                key=web.normalized_brave_key(brave_key.get());credential_store.save(key)
                brave_key.set(key);provider.set("Brave API")
                brave_status.set("Saved in Windows Credential Manager · Brave selected")
            except (OSError,ValueError,web.SearchBlocked) as exc:messagebox.showerror("Save Brave key",str(exc),parent=w)
        def test_brave():
            nonlocal brave_testing
            if brave_testing:return
            try:key=web.normalized_brave_key(brave_key.get())
            except web.SearchBlocked as exc:brave_status.set(str(exc));return
            if not messagebox.askyesno("Test Brave API","Send one test search directly to Brave? It may count toward your quota.",parent=w):return
            brave_testing=True;brave_status.set("Testing Brave · one request…")
            def worker():
                try:count=web.test_brave_key(key);message=f"Brave accepted key · test returned {count} results."
                except web.SearchBlocked as exc:message=str(exc)
                except Exception:message="Brave test could not connect or returned an unreadable response."
                pending.put(("brave_test",message))
            threading.Thread(target=worker,daemon=True).start()
        def forget_brave():
            if not messagebox.askyesno("Forget Brave key","Remove the saved Windows credential? This does not remove a separately configured environment variable.",parent=w):return
            try:
                credential_store.forget();brave_key.set("");provider.set("Research indexes (free)");brave_status.set("Saved key removed. Environment fallback may reload on restart.")
            except OSError as exc:messagebox.showerror("Forget Brave key",str(exc),parent=w)
        secret.bind("<Control-v>",lambda e:(paste_brave(),"break")[1])
        secret.bind("<Control-V>",lambda e:(paste_brave(),"break")[1])
        keybar=tk.Frame(w,bg=BG);keybar.pack(fill="x",padx=16,pady=3)
        for label,fn in (("Paste key",paste_brave),("Save API key",save_brave),("Test key",test_brave),("Forget",forget_brave)):
            ttk.Button(keybar,text=label,command=fn).pack(side="left",padx=(0,5))
        tk.Label(w,textvariable=brave_status,bg=BG,fg=PINK,wraplength=620,justify="left").pack(fill="x",padx=16)
        tk.Label(w,text="Optional SerpApi key (Google results, session only)",bg=BG,fg=MUTED).pack(anchor="w",padx=16)
        ttk.Entry(w,textvariable=google_key,show="•").pack(fill="x",padx=16)
        tk.Label(w,text="Approved public domains (one per line)",bg=BG,fg=GOLD).pack(anchor="w",padx=16,pady=(7,0))
        sites=tk.Text(w,height=4,wrap="none");sites.pack(fill="both",expand=True,padx=16);sites.insert("1.0","\n".join(approved))
        def save_sites():
            nonlocal approved
            if busy or cloud_busy:return messagebox.showinfo("Wait","Stop or finish current research first.",parent=w)
            try:
                approved=web.save_domains(backstage,[x.strip() for x in sites.get("1.0","end").splitlines() if x.strip()])
                sites.delete("1.0","end");sites.insert("1.0","\n".join(approved));status.set("Approved domains saved.")
            except Exception as exc:messagebox.showerror("Websites",str(exc),parent=w)
        footer=tk.Frame(w,bg=BG);footer.pack(fill="x",padx=16,pady=4)
        for i,(label,fn) in enumerate((("Save approved websites",save_sites),("Give Al a research mission",start_research),("Stop research",stop_research),("Review & approve draft",review_draft),("Journal",open_journal))):
            btn(footer,label,fn).grid(row=i//2,column=i%2,sticky="ew",padx=3,pady=2)
        footer.columnconfigure(0,weight=1);footer.columnconfigure(1,weight=1)
    def library_panel():
        try:subprocess.Popen([sys.executable,"-m","understudy2.librarian","--root",str(backstage.parent),"gui"],cwd=str(Path(__file__).resolve().parents[2]))
        except OSError as exc:messagebox.showerror("Reading Room",str(exc),parent=root)
    def laboratory_panel():
        w=popup("Laboratory","Inspect saved evidence without starting FLUX or modifying artwork.")
        btn(w,"Cowboy experiment evidence",lambda:technical_review("cowboy")).pack(fill="x",padx=16,pady=4)
        btn(w,"Review run by ID",review_id).pack(fill="x",padx=16,pady=4)
    def runpod_panel():
        nonlocal cloud_key,pod_id
        w=popup("RunPod","Manage an existing Pod. No automatic deployment. Your API key is held in this process only. A stopped Pod may still incur storage fees.")
        w.geometry("560x500")
        fields=tk.Frame(w,bg=BG);fields.pack(fill="x",padx=16,pady=6)
        key=tk.StringVar(value=cloud_key);pid=tk.StringVar(value=pod_id)
        for n,(label,var,secret) in enumerate((("API key",key,True),("Pod ID",pid,False))):
            tk.Label(fields,text=label,bg=BG,fg=TEXT).grid(row=n,column=0,sticky="w",padx=3,pady=3)
            ttk.Entry(fields,textvariable=var,show="*" if secret else "").grid(row=n,column=1,sticky="ew",padx=3,pady=3)
        fields.columnconfigure(1,weight=1)
        detail=tk.StringVar(value="Not checked. Enter an existing Pod ID.")
        tk.Label(w,textvariable=detail,bg=CHAT,fg="#35152c",wraplength=500,justify="left",padx=10,pady=10).pack(fill="x",padx=16)
        observed={}
        def credentials():
            nonlocal cloud_key,pod_id
            client=services.RunPod(key.get().strip());i=client.pod_id(pid.get().strip())
            cloud_key=key.get().strip();pod_id=i
            return client,i
        def show(info):
            observed.clear();observed.update(info)
            cost=info.get("cost");gpu=(info.get("gpu") or {}).get("id","GPU not reported")
            state=info.get("status") or "Unknown"
            summary=f"{info.get('name')} · {info['id']}\n{state} · {gpu}\n"+(f"Provider rate: ${cost}/hr" if isinstance(cost,(int,float)) else "Rate not reported; check console.")
            pod_status.set("RunPod · "+state+" (last check)")
            if w.winfo_exists():detail.set(summary)
        def refresh():
            try:
                c,i=credentials();observed.clear()
                cloud_task("Checking RunPod…",lambda:c.get(i),show)
            except Exception as exc:messagebox.showerror("RunPod",str(exc),parent=w)
        def action(kind):
            if busy or cloud_busy:return
            try:c,i=credentials()
            except Exception as exc:messagebox.showerror("RunPod",str(exc),parent=w);return
            if observed.get("id")!=i or kind not in (observed.get("actions") or []):
                messagebox.showinfo("Check first","Refresh this Pod before requesting an available action.",parent=w);return
            cost=observed.get("cost")
            if kind=="start" and not isinstance(cost,(int,float)):
                messagebox.showinfo("Unknown rate","Check the current rate and start from the RunPod console instead.",parent=w);return
            warning=(f"Start {i} at last reported ${cost}/hr? Billing begins when allocated and continues while running. Rate/availability may change." if kind=="start" else f"Stop {i}? Confirm that all needed Pod data is backed up. Container disk can be lost. Storage fees may remain.")
            if not messagebox.askyesno(kind.title()+" Pod",warning,parent=w):return
            observed.clear();pod_status.set("RunPod · "+kind+" requested; refresh to verify")
            cloud_task("Requesting "+kind+"…",lambda:c.action(i,kind,expected_cost=cost),show)
        for label,fn in (("Refresh status / hourly rate",refresh),("Start existing Pod",lambda:action("start")),("Stop existing Pod",lambda:action("stop")),("Test Gemma SSH tunnel",lambda:cloud_task("Checking tunnel…",services.probe_tunnel,lambda x:messagebox.showinfo("Empire",x,parent=root))),("Open RunPod console",lambda:webbrowser.open("https://console.runpod.io/pods"))):
            btn(w,label,fn).pack(fill="x",padx=16,pady=2)
    def drive_panel():
        w=popup("Google Drive","Your Drive is storage, not a running AI. This uses your existing local rclone remote named alphonse. No automatic upload.")
        w.geometry("560x460")
        result=tk.Text(w,height=8,wrap="word",bg=CHAT,fg="#35152c");result.pack(fill="both",expand=True,padx=16,pady=6)
        def show(value):
            if w.winfo_exists():result.delete("1.0","end");result.insert("1.0",value)
        def checked(value):drive_state.set("Drive · verified (last check)");show(value)
        def backup():
            if messagebox.askyesno("Upload private archive?","Upload conversations, personal memory and approved research SQLite snapshots to your Alphonse-Empire/Backups/GreenRoom folder? No credential files or model weights included.",parent=w):
                cloud_task("Backing up private archive…",lambda:services.snapshot(archive),lambda x:show("Verified backup:\n"+x))
        for label,fn in (("Check storage & connection",lambda:cloud_task("Checking Drive…",services.drive_status,checked)),("List model backups",lambda:cloud_task("Listing model folders…",services.drive_models,show)),("Backup private chat & memory",backup),("Open Google Drive",lambda:webbrowser.open("https://drive.google.com/drive/my-drive"))):
            btn(w,label,fn).pack(fill="x",padx=16,pady=2)
    def settings_panel():
        w=popup("Settings","Home uses your existing local model. Empire uses Gemma 3 27B over a separately established SSH tunnel; selecting Empire does not start a Pod. Internet resets off at launch.")
        ttk.Label(w,text="Character").pack(anchor="w",padx=16)
        b=ttk.Combobox(w,textvariable=profile,values=list(THEMES),state="readonly");b.pack(fill="x",padx=16,pady=4);b.bind("<<ComboboxSelected>>",change_theme)
        btn(w,"Memory editor",open_memories).pack(fill="x",padx=16,pady=6)
        btn(w,"Open original Green Room",lambda:subprocess.Popen([sys.executable,"-m","understudy2.greenroom.lounge","--root",str(backstage.parent)],cwd=str(Path(__file__).resolve().parents[2]))).pack(fill="x",padx=16)
    workload_window=None
    def workloads():
        nonlocal workload_window
        if workload_window is not None and workload_window.winfo_exists():
            workload_window.lift();return
        if busy or cloud_busy:status.set("Wait for the current task first.");return
        workload_window=workload_ui.open_panel(root,backstage,lambda:tuple(attachments),lambda:busy or cloud_busy,sync_busy,runpod_panel)
    academy_window=None
    def academy_panel():
        nonlocal academy_window
        if academy_window is not None and academy_window.winfo_exists():academy_window.lift();return
        if busy or cloud_busy:status.set("Wait for the current task first.");return
        academy_window=academy_ui.open_panel(root,backstage,con.brain,lambda:tuple(attachments),lambda:busy or cloud_busy,sync_busy,start_research,workloads,open_journal)
    menubar.add_command(label="Academy",command=academy_panel)
    menubar.add_command(label="Empire Workloads",command=workloads)
    def bonbon_preferences():
        bb.open_preferences(root,backstage)
    ttk.Button(nav,text="+ New conversation",style="Accent.TButton",command=clear_chat).pack(fill="x",pady=(3,7))
    ttk.Button(nav,text="Preferences & opinions",command=bonbon_preferences).pack(fill="x",pady=2)
    ttk.Button(nav,text="Journal",command=open_journal).pack(fill="x",pady=2)
    ttk.Button(nav,text="Research a topic",command=start_research).pack(fill="x",pady=2)
    ttk.Button(nav,text="Stop research",command=stop_research).pack(fill="x",pady=2)
    if "open_exploration" in locals():
        ttk.Button(nav,text="Study a website",command=open_exploration).pack(fill="x",pady=2)
    for label,fn in (("Academy",academy_panel),("Atelier / rendering",workloads),("Conversations",lambda:entry.focus_set()),("Memory",open_memories),("Library",library_panel),("Internet settings",research_panel),("Experiments",laboratory_panel),("RunPod",runpod_panel),("Google Drive",drive_panel),("Settings",settings_panel)):
        btn(nav,label,fn).pack(fill="x",pady=2)
    # Quick controls below the existing animated raven.
    quick=tk.Frame(portrait,bg=PANEL);quick.grid(row=9,column=0,sticky="ew",padx=12,pady=(0,8))
    tk.Label(quick,text="PROCESSING MODE",bg=PANEL,fg=GOLD,font=("Segoe UI",9,"bold")).pack(anchor="w")
    modes=tk.Frame(quick,bg=PANEL);modes.pack(fill="x")
    def choose_brain(mode):
        if not busy and not cloud_busy:chat_mode.set(mode)
    btn(modes,"Home",lambda:choose_brain("Fast CPU")).pack(side="left",expand=True,fill="x")
    btn(modes,"Empire",lambda:choose_brain(empire.MODE)).pack(side="left",expand=True,fill="x")
    ttk.Checkbutton(quick,text="Internet research",variable=internet,command=toggle_internet).pack(anchor="w",pady=2)
    btn(quick,"Allowed websites / research",research_panel).pack(fill="x")
    tk.Label(quick,textvariable=pod_status,bg=PANEL,fg=GOLD,wraplength=260).pack(anchor="w",pady=(6,0))
    btn(quick,"RunPod controls",runpod_panel).pack(fill="x")
    tk.Label(quick,textvariable=drive_state,bg=PANEL,fg=GOLD,wraplength=260).pack(anchor="w",pady=(6,0))
    btn(quick,"Google Drive controls",drive_panel).pack(fill="x")
    try:
        n,skipped=unified_art.import_transcripts(archive)
        if n:status.set(f"Imported {n} stencil conversations into Green Room.")
        if skipped:status.set(f"Imported {n}; {skipped} old transcript files skipped. Originals retained.")
    except Exception as exc:status.set("Old transcript import unavailable: "+str(exc))
    # BONBON_BLOOM_1
    from . import bloom
    growth=bloom.Shelf(backstage)
    def open_growth():
        bloom.open_book(root,growth,entry,log,lambda:busy or cloud_busy)
    ttk.Button(nav,text="Growth journal",style="Accent.TButton",command=open_growth).pack(before=nav.winfo_children()[0],fill="x",pady=4)
    menubar.add_command(label="Bloom",command=open_growth)
    root.bind("<Control-j>",lambda event:open_growth())
    initial=archive.list()
    if initial:load_chat(initial[0][0])
    else:clear_chat()
    # Alphonse one-click connect v1
    if os.environ.get("UNDERSTUDY_EMPIRE_AUTO")=="1":
        chat_mode.set(empire.MODE)
        if empire.MODEL not in tuple(model_combo["values"]):
            model_combo.configure(values=tuple(model_combo["values"])+(empire.MODEL,))
        model.set(empire.MODEL)
        status.set("Gemma 27B · existing RunPod tunnel connected. Send a message to test inference.")
    # ALPHONSE_ORCHESTRATION_V3
    def open_orchestration():
        from . import orchestration_ui as _orch_ui
        return _orch_ui.open_panel(root,backstage,con.brain,lambda:busy or cloud_busy,sync_busy)
    menubar.add_command(label="Orchestration",command=open_orchestration)
    ttk.Button(nav,text="Orchestration",command=open_orchestration).pack(fill="x",pady=2)
    # ALPHONSE_PERCEPTION_1
    def open_perception():
        from . import perception_ui
        return perception_ui.open_panel(root,backstage,con.brain,lambda:busy or cloud_busy,sync_busy)
    menubar.add_command(label="Perception",command=open_perception)
    root.protocol("WM_DELETE_WINDOW",close);refresh_count();root.after(80,poll);root.after(100,cloud_poll);entry.focus_set();root.mainloop()

def main():
    p=argparse.ArgumentParser(description="Alphonse — The Empire control center")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[3]);a=p.parse_args()
    launch(a.root.resolve()/"backstage")
if __name__=="__main__":main()

# Alphonse natural chat v1
