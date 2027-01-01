"""Standalone local Tk review room. No remote calls or generation."""
from __future__ import annotations
import json
from pathlib import Path
from queue import Queue, Empty
import threading
from datetime import datetime
import uuid
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from PIL import Image, ImageTk
from .engine import assess, read_image, director_prompt, validate_model_plan
from .memory import default_db, counts, remember, list_feedback, lessons, save_lesson, forget_lesson
from .ollama_review import PORTS, installed_names
from .stencil_chat import chat_reply, save_transcript, MAX_USER

CREAM="#fff9f2"; PINK="#fbe3eb"; CHERRY="#a71949"; INK="#452837"
LAVENDER="#ebe1fa"; MUTED="#785866"; WHITE="#ffffff"; BORDER="#e7c6d4"
STYLES={"Icon":"icon","Noir":"noir","Art Nouveau":"art-nouveau","Engraving":"engraving"}
ISSUES={"Too dark":"too_dark","Too light":"too_light","Lost likeness":"lost_likeness",
        "Lost highlights":"lost_highlights","Too busy":"too_busy","Too much background":"too_much_background",
        "Wrong material":"wrong_material","Unwanted tones":"non_binary","Excellent":"excellent","Other":"other"}
IMAGE_TYPES=[("Pictures","*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff"),("All files","*.*")]
ACTION_LABELS={"review_tonal_balance":"Inspect tonal balance","inspect_face":"Inspect facial details if present",
               "compare_lora_off":"Consider a LoRA-off comparison","compare_lower_lora":"Consider a lower LoRA strength",
               "inspect_before_binarization":"Inspect intermediate artwork","review_cleanup":"Inspect palette and cleanup",
               "request_alignment":"Check composition and alignment","review_likeness":"Review likeness and expression",
               "retain_current":"Retain current artwork"}

def clamp(v):return max(0,min(1,v))
def normalize_drag(start,end,box):
    x0,y0,x1,y1=box
    if x1<=x0 or y1<=y0:return None
    ax,ay=clamp((start[0]-x0)/(x1-x0)),clamp((start[1]-y0)/(y1-y0))
    bx,by=clamp((end[0]-x0)/(x1-x0)),clamp((end[1]-y0)/(y1-y0))
    x,y=min(ax,bx),min(ay,by);w,h=abs(ax-bx),abs(ay-by)
    return (x,y,w,h) if w>=.02 and h>=.02 else None

class Preview(tk.Canvas):
    def __init__(self,parent,*,select_region=False,on_change=None):
        super().__init__(parent,bg=WHITE,highlightthickness=1,highlightbackground=BORDER,width=350,height=320,cursor="crosshair" if select_region else "arrow")
        self.original=None;self.photo=None;self.box=None;self.roi=None;self.anchor=None
        self.select_region=select_region;self.on_change=on_change
        self.bind("<Configure>",lambda e:self.redraw())
        if select_region:
            self.bind("<ButtonPress-1>",self.press)
            self.bind("<B1-Motion>",self.drag)
            self.bind("<ButtonRelease-1>",self.release)
    def load(self,path):
        array,_=read_image(path)
        self.original=Image.fromarray(array)
        self.roi=None;self.anchor=None;self.redraw()
    def redraw(self,temporary=None):
        self.delete("all")
        w,h=max(1,self.winfo_width()),max(1,self.winfo_height())
        if self.original is None:
            self.create_text(w/2,h/2,text="Choose an image",fill=MUTED,font=("Segoe UI",12))
            self.box=None;return
        im=self.original.copy();im.thumbnail((max(1,w-16),max(1,h-16)),Image.Resampling.LANCZOS)
        self.photo=ImageTk.PhotoImage(im)
        x=(w-im.width)/2;y=(h-im.height)/2
        self.box=(x,y,x+im.width,y+im.height)
        self.create_image(x,y,image=self.photo,anchor="nw")
        roi=temporary if temporary is not None else self.roi
        if roi:
            a,b,c,d=self.box;rx,ry,rw,rh=roi
            self.create_rectangle(a+rx*(c-a),b+ry*(d-b),a+(rx+rw)*(c-a),b+(ry+rh)*(d-b),outline=CHERRY,width=3)
    def press(self,e):
        if self.box and self.box[0]<=e.x<=self.box[2] and self.box[1]<=e.y<=self.box[3]:
            self.anchor=(e.x,e.y)
    def drag(self,e):
        if self.anchor and self.box:
            region=normalize_drag(self.anchor,(e.x,e.y),self.box)
            if region:self.redraw(region)
    def release(self,e):
        if self.anchor and self.box:
            region=normalize_drag(self.anchor,(e.x,e.y),self.box)
            self.anchor=None
            if region:
                self.roi=region
                if self.on_change:self.on_change()
            self.redraw()
    def clear_region(self):
        self.roi=None;self.anchor=None;self.redraw()
        if self.on_change:self.on_change()

class ReviewRoom:
    def __init__(self,root):
        self.root=root;root.title("Alphonse · STENCIL CHAT 0.4.1");root.geometry("1240x790");root.minsize(940,680);root.configure(bg=CREAM)
        self.source=None;self.stencil=None;self.report=None;self.report_path=None;self.revision=0;self.busy=False;self.queue=Queue()
        self.db=default_db()
        self.ai_busy=False;self.ai_queue=Queue();self.ai_ticket=0
        self.dialogue=[];self.session_id=uuid.uuid4().hex;self.pending_question=None;self.chat_confirmed=None;self.session_model=None;self.send_after_assessment=None
        self.mode=tk.StringVar(value="Home (local)");self.model=tk.StringVar(value="")
        self.style=tk.StringVar(value="Icon");self.lora=tk.StringVar(value="Unknown");self.aligned=tk.BooleanVar(value=False)
        self.issue=tk.StringVar(value="Select feedback");self.status=tk.StringVar(value="Choose an original photo and its matching stencil.")
        self.metric=tk.StringVar(value="—");self.paper=tk.StringVar(value="—");self.palette=tk.StringVar(value="—")
        self.style_ui()
        self.build()
        for var in (self.style,self.lora,self.aligned):var.trace_add("write",lambda *_:self.invalidate())
        self.mode.trace_add("write",lambda *_:self.connection_changed())
        self.model.trace_add("write",lambda *_:self.update_ai_button())
        self.refresh_memory()
    def style_ui(self):
        style=ttk.Style(self.root);style.theme_use("clam")
        style.configure(".",font=("Segoe UI",10),background=CREAM,foreground=INK)
        style.configure("TButton",padding=(9,6),background=PINK,foreground=CHERRY,bordercolor=BORDER)
        style.map("TButton",background=[("active","#f4cad9"),("disabled","#f5edf0")],foreground=[("disabled","#a5929a")])
        style.configure("Primary.TButton",background=CHERRY,foreground=WHITE,font=("Segoe UI Semibold",11),padding=(13,8))
        style.map("Primary.TButton",background=[("active","#8f133c"),("disabled","#e4c5d0")])
        style.configure("TCombobox",fieldbackground=WHITE,foreground=INK,selectbackground=PINK,selectforeground=INK,padding=3)
        style.configure("TCheckbutton",background=CREAM,foreground=INK)
        style.configure("TNotebook",background=CREAM,borderwidth=0)
        style.configure("TNotebook.Tab",padding=(13,7),background=LAVENDER,foreground=INK)
        style.map("TNotebook.Tab",background=[("selected",WHITE)],foreground=[("selected",CHERRY)])
    def label(self,parent,text,**kw):
        return tk.Label(parent,text=text,bg=kw.pop("bg",CREAM),fg=kw.pop("fg",INK),font=kw.pop("font",("Segoe UI",10)),**kw)
    def build(self):
        head=tk.Frame(self.root,bg=CHERRY,padx=20,pady=13);head.pack(fill="x")
        self.label(head,"Alphonse",bg=CHERRY,fg=WHITE,font=("Georgia",23,"bold")).pack(side="left")
        self.label(head,"STENCIL CHAT 0.4.1",bg=CHERRY,fg="#fbdde7",font=("Segoe UI Semibold",10)).pack(side="left",padx=16)
        self.label(head,"Chat, critique & teach",bg=CHERRY,fg=WHITE,font=("Segoe UI",10)).pack(side="right")
        controls=tk.Frame(self.root,bg=CREAM,padx=16,pady=10);controls.pack(fill="x")
        self.label(controls,"Style").pack(side="left")
        ttk.Combobox(controls,textvariable=self.style,values=list(STYLES),state="readonly",width=14).pack(side="left",padx=(5,14))
        self.label(controls,"LoRA").pack(side="left")
        ttk.Combobox(controls,textvariable=self.lora,values=["Unknown","On","Off"],state="readonly",width=9).pack(side="left",padx=(5,14))
        ttk.Checkbutton(controls,text="Matching framing / alignment",variable=self.aligned).pack(side="left")
        self.assess_button=ttk.Button(controls,text="Assess artwork",style="Primary.TButton",command=self.start_assessment,state="disabled");self.assess_button.pack(side="right")
        body=ttk.Panedwindow(self.root,orient="horizontal");body.pack(fill="both",expand=True,padx=16,pady=(0,8))
        art=tk.Frame(body,bg=CREAM);side=tk.Frame(body,bg=CREAM);body.add(art,weight=3);body.add(side,weight=2)
        art.columnconfigure((0,1),weight=1,uniform="preview");art.rowconfigure(1,weight=1)
        for idx,caption in enumerate(("Original photograph","Stencil proof")):
            bar=tk.Frame(art,bg=CREAM,pady=5);bar.grid(row=0,column=idx,sticky="ew",padx=(0,8))
            self.label(bar,caption,font=("Segoe UI Semibold",12)).pack(side="left")
            ttk.Button(bar,text="Choose",command=lambda i=idx:self.choose(i)).pack(side="right")
        self.source_preview=Preview(art);self.source_preview.grid(row=1,column=0,sticky="nsew",padx=(0,8))
        self.stencil_preview=Preview(art,select_region=True,on_change=self.invalidate);self.stencil_preview.grid(row=1,column=1,sticky="nsew",padx=(0,8))
        self.source_name=self.label(art,"No original selected",fg=MUTED,wraplength=280,anchor="w",justify="left");self.source_name.grid(row=2,column=0,sticky="ew",padx=(0,8))
        self.stencil_name=self.label(art,"No stencil selected",fg=MUTED,wraplength=280,anchor="w",justify="left");self.stencil_name.grid(row=2,column=1,sticky="ew",padx=(0,8))
        region=tk.Frame(art,bg=CREAM,pady=6);region.grid(row=3,column=0,columnspan=2,sticky="ew",padx=(0,8))
        self.region_label=self.label(region,"Full proof · Drag on stencil to select a region",fg=MUTED,anchor="w");self.region_label.pack(side="left",fill="x",expand=True)
        ttk.Button(region,text="Clear region",command=self.stencil_preview.clear_region).pack(side="right")
        tab=ttk.Notebook(side);tab.pack(fill="both",expand=True)
        review=tk.Frame(tab,bg=WHITE,padx=12,pady=10);memory=tk.Frame(tab,bg=WHITE,padx=12,pady=10)
        tab.add(review,text="Assessment")
        ai=tk.Frame(tab,bg=WHITE,padx=12,pady=10);tab.add(ai,text="Chat with Alphonse")
        tab.add(memory,text="Memory");tab.select(ai)
        self.label(ai,"Studio conversation",bg=WHITE,fg=CHERRY,font=("Segoe UI Semibold",15)).pack(anchor="w")
        self.label(ai,"Ask, disagree, and teach while viewing the proof.",bg=WHITE,fg=MUTED,wraplength=340,justify="left",anchor="w").pack(fill="x",pady=(3,7))
        connection=tk.Frame(ai,bg=WHITE);connection.pack(fill="x")
        ttk.Combobox(connection,textvariable=self.mode,values=list(PORTS),state="readonly",width=21).pack(side="left",fill="x",expand=True,padx=(0,5))
        self.discover_button=ttk.Button(connection,text="Find models",command=self.discover_models);self.discover_button.pack(side="right")
        self.model_box=ttk.Combobox(ai,textvariable=self.model,values=[],state="readonly");self.model_box.pack(fill="x",pady=(6,5))
        self.ai_text=self.text_panel(ai)
        self.ai_text.tag_configure("mel",foreground=CHERRY,font=("Segoe UI Semibold",10))
        self.ai_text.tag_configure("al",foreground="#694299",font=("Segoe UI Semibold",10))
        self.set_text(self.ai_text,"Choose both images and find a vision model. Type a question or correction. Local measurements are prepared automatically when needed.")
        composer=tk.Frame(ai,bg=WHITE);composer.pack(fill="x",pady=(6,0))
        self.chat_entry=tk.Text(composer,height=3,wrap="word",bg=CREAM,fg=INK,font=("Segoe UI",10),relief="solid",bd=1)
        self.chat_entry.pack(fill="x",pady=(0,5))
        self.chat_entry.bind("<Control-Return>",lambda e:self.send_chat() or "break")
        actions=tk.Frame(composer,bg=WHITE);actions.pack(fill="x")
        self.ask_button=ttk.Button(actions,text="Send",style="Primary.TButton",command=self.send_chat,state="disabled");self.ask_button.pack(side="right")
        self.teach_button=ttk.Button(actions,text="Remember correction",command=self.teach,state="disabled");self.teach_button.pack(side="left")
        ttk.Button(composer,text="New conversation",command=self.reset_chat).pack(anchor="w",pady=(4,0))
        metrics=tk.Frame(review,bg=WHITE);metrics.pack(fill="x",pady=(0,8))
        for i,(label,var,tint) in enumerate((("Ink",self.metric,PINK),("Paper-like",self.paper,LAVENDER),("Off-palette",self.palette,"#fff0d9"))):
            box=tk.Frame(metrics,bg=tint,padx=7,pady=9);box.grid(row=0,column=i,sticky="nsew",padx=(0,4));metrics.columnconfigure(i,weight=1)
            self.label(box,label,bg=tint,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w")
            self.label(box,"",bg=tint,fg=CHERRY,font=("Segoe UI Semibold",17),textvariable=var).pack(anchor="w")
        self.label(review,"Recommended review",bg=WHITE,font=("Segoe UI Semibold",12)).pack(anchor="w")
        self.review_text=self.text_panel(review)
        self.set_text(self.review_text,"Select both images and choose Assess artwork. Results are measurements and review suggestions, not a score.")
        buttons=tk.Frame(review,bg=WHITE);buttons.pack(fill="x",pady=(7,0))
        self.prompt_button=ttk.Button(buttons,text="Copy Alphonse prompt",command=self.copy_prompt,state="disabled");self.prompt_button.pack(side="left")
        self.plan_button=ttk.Button(buttons,text="Validate plan JSON",command=self.validate_plan);self.plan_button.pack(side="right")
        self.label(memory,"Saved artist preferences",bg=WHITE,font=("Segoe UI Semibold",12)).pack(anchor="w")
        self.memory_text=self.text_panel(memory)
        memory_actions=tk.Frame(memory,bg=WHITE);memory_actions.pack(fill="x",pady=(5,0))
        ttk.Button(memory_actions,text="Forget lesson by ID",command=self.forget).pack(side="left")
        ttk.Button(memory_actions,text="Refresh",command=self.refresh_memory).pack(side="right")
        feedback=tk.Frame(self.root,bg=PINK,padx=16,pady=8);feedback.pack(fill="x",padx=16,pady=(0,8))
        self.label(feedback,"Teach Alphonse",bg=PINK,fg=CHERRY,font=("Segoe UI Semibold",12)).pack(anchor="w")
        line=tk.Frame(feedback,bg=PINK);line.pack(fill="x",pady=(5,0))
        self.feedback_choice=ttk.Combobox(line,textvariable=self.issue,values=list(ISSUES),state="readonly",width=20);self.feedback_choice.pack(side="left",padx=(0,8))
        self.note=tk.Entry(line,bg=WHITE,fg=INK,relief="solid",bd=1,font=("Segoe UI",10));self.note.pack(side="left",fill="x",expand=True,ipady=5,padx=(0,8))
        self.save_button=ttk.Button(line,text="Save feedback",style="Primary.TButton",command=self.save_feedback,state="disabled");self.save_button.pack(side="right")
        self.label(feedback,"Optional note: what should he preserve or change?",bg=PINK,fg=MUTED,font=("Segoe UI",9)).pack(anchor="w",pady=(3,0))
        self.label(self.root,"",textvariable=self.status,fg=MUTED,anchor="w",padx=16,pady=5).pack(fill="x")
    def text_panel(self,parent):
        frame=tk.Frame(parent,bg=WHITE);frame.pack(fill="both",expand=True,pady=(5,0))
        t=tk.Text(frame,wrap="word",bg=WHITE,fg=INK,font=("Segoe UI",10),relief="flat",padx=4,pady=4,height=10)
        bar=ttk.Scrollbar(frame,orient="vertical",command=t.yview);t.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y");t.pack(side="left",fill="both",expand=True);return t
    def set_text(self,widget,value):
        widget.configure(state="normal");widget.delete("1.0","end");widget.insert("1.0",value);widget.configure(state="disabled")
    def choose(self,index):
        path=filedialog.askopenfilename(title="Choose original photo" if index==0 else "Choose stencil proof",filetypes=IMAGE_TYPES)
        if not path:return
        try:
            preview=self.source_preview if index==0 else self.stencil_preview;preview.load(path)
        except Exception as e:messagebox.showerror("Cannot open image",str(e));return
        if index==0:self.source=Path(path);self.source_name.configure(text=self.source.name)
        else:self.stencil=Path(path);self.stencil_name.configure(text=self.stencil.name)
        self.aligned.set(False)
        self.invalidate()
    def invalidate(self):
        self.revision+=1;self.report=None;self.report_path=None;self.send_after_assessment=None
        self.metric.set("—");self.paper.set("—");self.palette.set("—")
        self.prompt_button.configure(state="disabled");self.save_button.configure(state="disabled")
        self.region_label.configure(text="Selected region · Drag to change" if self.stencil_preview.roi else "Full proof · Drag on stencil to select a region")
        self.assess_button.configure(state="normal" if self.source and self.stencil and not self.busy else "disabled")
        self.set_text(self.review_text,"Select Assess artwork to refresh measurements for the current inputs.")
        self.status.set("Inputs changed. Run an assessment." if self.source and self.stencil else "Choose an original photo and matching stencil.")
        self.refresh_memory()
        self.update_ai_button()
        self.reset_chat("New artwork or settings selected. Type your message to start a new conversation.")
    def update_ai_button(self):
        if hasattr(self,"ask_button"):
            ready=self.source and self.stencil and self.model.get() and not self.ai_busy and not self.busy
            self.ask_button.configure(state="normal" if ready else "disabled")
            self.teach_button.configure(state="normal" if self.report is not None and any(x["role"]=="user" for x in self.dialogue) and not self.ai_busy else "disabled")
    def connection_changed(self):
        self.ai_ticket+=1
        self.model.set("")
        self.model_box.configure(values=[])
        self.update_ai_button()
        self.reset_chat("Connection changed. Find installed models on the selected endpoint.")
    def start_ai(self,kind,fn):
        if self.ai_busy:return
        self.ai_busy=True;self.ai_ticket+=1;ticket=self.ai_ticket;rev=self.revision
        self.discover_button.configure(state="disabled");self.update_ai_button()
        def work():
            try:self.ai_queue.put((kind,ticket,rev,fn(),None))
            except Exception as exc:self.ai_queue.put((kind,ticket,rev,None,str(exc)))
        threading.Thread(target=work,daemon=True).start();self.root.after(80,self.poll_ai)
    def discover_models(self):
        port=PORTS[self.mode.get()]
        self.set_text(self.ai_text,"Checking installed model names…")
        self.start_ai("models",lambda:installed_names(port))
    def reset_chat(self,message=None):
        self.ai_ticket+=1; self.dialogue=[]; self.session_id=uuid.uuid4().hex
        self.pending_question=None;self.chat_confirmed=None;self.session_model=None
        self.set_text(self.ai_text,message if isinstance(message,str) else "New conversation. Previous completed turns remain in the local conversation archive.")
        self.update_ai_button()
    def render_chat(self,tail=None):
        self.ai_text.configure(state="normal");self.ai_text.delete("1.0","end")
        for turn in self.dialogue:
            role=turn["role"];tag="mel" if role=="user" else "al"
            self.ai_text.insert("end","Mel\n" if role=="user" else "Alphonse\n",tag)
            self.ai_text.insert("end",turn["content"]+"\n\n")
        if tail:self.ai_text.insert("end",tail+"\n")
        self.ai_text.configure(state="disabled");self.ai_text.see("end")
    def send_chat(self):
        if not self.source or not self.stencil or not self.model.get() or self.ai_busy or self.busy:return
        q=self.chat_entry.get("1.0","end-1c").strip()
        if not q:return
        if len(q)>MAX_USER:messagebox.showinfo("Long message","Keep the message within 2500 characters.");return
        mode=self.mode.get();model=self.model.get();port=PORTS[mode]
        if self.report is None:
            self.send_after_assessment=(mode,model,q)
            self.start_assessment();return
        if self.session_model and self.session_model!=(mode,model):
            if not messagebox.askyesno("Change model?","Keep the earlier transcript in its archive and start a new conversation with this model?"):return
            self.reset_chat()
        if self.chat_confirmed!=(mode,model,self.report["source_sha256"],self.report["stencil_sha256"]):
            if not messagebox.askyesno("Start visual conversation",f"Send both reduced-resolution photos and conversation context to {model} via {mode}? Each follow-up includes the same previews and recent turns. An existing RunPod tunnel may incur compute charges. No Pod starts automatically."):
                return
            self.chat_confirmed=(mode,model,self.report["source_sha256"],self.report["stencil_sha256"])
        self.session_model=(mode,model)
        report,source,stencil=self.report,self.source,self.stencil
        history=[x.copy() for x in self.dialogue];self.pending_question=q
        self.chat_entry.delete("1.0","end");self.render_chat("Mel: "+q+"\n\nAlphonse is thinking…")
        self.start_ai("chat",lambda:chat_reply(port,model,source,stencil,report,history,q,self.db))
    def teach(self):
        if not self.report or self.ai_busy:return
        latest=next((x["content"] for x in reversed(self.dialogue) if x["role"]=="user"),None)
        if not latest:return
        note=simpledialog.askstring("Remember artistic lesson","Edit your own correction into a reusable lesson for this style. It will be recalled in later chats; it does not retrain model weights.",initialvalue=latest[:1200],parent=self.root)
        if note is None:return
        try:save_lesson(self.db,self.report,note)
        except Exception as e:messagebox.showerror("Could not save lesson",str(e));return
        self.refresh_memory();self.status.set("Lesson remembered. Alphonse can consult it during future conversations.")
    def forget(self):
        lesson_id=simpledialog.askinteger("Forget lesson","Enter the lesson ID shown in Memory:",parent=self.root,minvalue=1)
        if lesson_id is None:return
        if not messagebox.askyesno("Forget lesson","Remove this artist-approved lesson from future retrieval? Conversation history is not erased."):return
        if forget_lesson(self.db,STYLES[self.style.get()],lesson_id):self.refresh_memory();self.status.set("Lesson removed.")
        else:messagebox.showinfo("Not found","No lesson with this ID in the selected style.")
    def poll_ai(self):
        try:kind,ticket,rev,result,error=self.ai_queue.get_nowait()
        except Empty:self.root.after(100,self.poll_ai);return
        self.ai_busy=False;self.discover_button.configure(state="normal");self.update_ai_button()
        if ticket!=self.ai_ticket or (kind=="chat" and rev!=self.revision):
            self.pending_question=None;return
        if error:
            if kind=="chat" and self.pending_question:
                self.chat_entry.insert("1.0",self.pending_question);self.pending_question=None
                self.render_chat("Reply unavailable: "+error+"\nNo lesson was saved. You may retry explicitly.")
            else:self.set_text(self.ai_text,error)
            self.update_ai_button();return
        if kind=="models":
            self.model_box.configure(values=result);self.model.set(result[0] if len(result)==1 else "")
            self.render_chat("Choose an installed vision model. Vision support is checked before photos are sent." if result else "No eligible installed models found.")
            self.update_ai_button();return
        if kind!="chat" or not self.pending_question:return
        self.dialogue.extend([{"role":"user","content":self.pending_question},{"role":"assistant","content":result["answer"]}])
        self.pending_question=None;self.render_chat()
        try:
            dest=self.db.parent/"conversations"/("chat-"+self.session_id+".json")
            mode,model=self.session_model
            save_transcript(dest,self.report,self.dialogue,model,mode)
            self.status.set("Conversation saved locally. "+("Recalled "+str(len(result["lesson_ids"]))+" approved lesson(s)." if result["lesson_ids"] else "No saved lesson needed.")+" Older turns beyond the recent four exchanges are archived, not resent.")
        except OSError:self.status.set("Reply displayed; saving conversation failed.")
        self.update_ai_button()
    def start_assessment(self):
        if self.busy or not(self.source and self.stencil):return
        self.busy=True;self.assess_button.configure(state="disabled");self.save_button.configure(state="disabled");self.prompt_button.configure(state="disabled")
        self.status.set("Assessing locally…");self.update_ai_button()
        meta=(self.revision,self.source,self.stencil,STYLES[self.style.get()],self.stencil_preview.roi,self.aligned.get(),None if self.lora.get()=="Unknown" else self.lora.get().lower())
        def work():
            rev,src,dst,style,roi,aligned,lora=meta
            try:self.queue.put((rev,assess(src,dst,style=style,roi=roi,aligned=aligned,lora=lora,preferences=counts(self.db,style)),None))
            except Exception as exc:self.queue.put((rev,None,str(exc)))
        threading.Thread(target=work,daemon=True).start()
        self.root.after(50,self.poll)
    def poll(self):
        try:rev,report,error=self.queue.get_nowait()
        except Empty:self.root.after(100,self.poll);return
        self.busy=False;self.assess_button.configure(state="normal" if self.source and self.stencil else "disabled")
        if rev!=self.revision:self.send_after_assessment=None;self.status.set("Inputs changed; assess the current pair again.");self.update_ai_button();return
        if error:self.send_after_assessment=None;messagebox.showerror("Assessment failed",error);self.status.set("Assessment failed.");self.update_ai_button();return
        self.report=report
        try:
            dest=self.db.parent/"reviews";dest.mkdir(parents=True,exist_ok=True)
            self.report_path=dest/(datetime.now().strftime("review-%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8]+".json")
            self.report_path.write_text(json.dumps(report,indent=2),encoding="utf8")
        except OSError as exc:self.report_path=None;messagebox.showwarning("Report not saved",str(exc))
        m=report["stencil_metrics"]
        self.metric.set(f'{m["ink_fraction"]:.0%}');self.paper.set(f'{m["paper_like_fraction"]:.0%}');self.palette.set(f'{m["off_palette_fraction"]:.0%}')
        text=[]
        for a in report["review_plan"]:
            text.extend([ACTION_LABELS.get(a["action"],a["action"]),a["reason"],""])
        text.extend(["Measurements are advisory. No image was modified; no model was invoked."])
        self.set_text(self.review_text,"\n".join(text))
        self.prompt_button.configure(state="normal");self.save_button.configure(state="normal");self.update_ai_button()
        self.status.set(f"Assessment saved: {self.report_path}" if self.report_path else "Assessment completed; report not saved.")
        pending=self.send_after_assessment;self.send_after_assessment=None
        if pending==(self.mode.get(),self.model.get(),self.chat_entry.get("1.0","end-1c").strip()):
            self.send_chat()
    def copy_prompt(self):
        if self.report is None:return
        self.root.clipboard_clear();self.root.clipboard_append(director_prompt(self.report))
        self.status.set("Prompt copied. Attach both images separately in a multimodal chat.")
    def validate_plan(self):
        filename=filedialog.askopenfilename(title="Choose model review plan JSON",filetypes=[("JSON","*.json")])
        if not filename:return
        try:validate_model_plan(json.loads(Path(filename).read_text(encoding="utf8")))
        except Exception as e:messagebox.showerror("Plan rejected",str(e));return
        messagebox.showinfo("Valid review plan","Structure and approved action names validated. No actions executed.")
    def save_feedback(self):
        if self.report is None:return
        issue=ISSUES.get(self.issue.get())
        if not issue:messagebox.showinfo("Choose feedback","Choose a feedback category first.");return
        try:remember(self.db,self.report,issue,self.note.get())
        except Exception as e:messagebox.showerror("Could not save",str(e));return
        self.note.delete(0,"end");self.issue.set("Select feedback");self.refresh_memory()
        self.status.set("Feedback saved locally. Relevant categories guide future assessments.")
    def refresh_memory(self):
        style=STYLES[self.style.get()]
        try:
            c=counts(self.db,style);entries=list_feedback(self.db,style)
            text=["No saved feedback for this style."] if not c else ["Issue counts:"]+[f"  {k.replace('_',' ').title()}: {v}" for k,v in c.items()]+["","Saved feedback:"]+[f"{x['issue'].replace('_',' ').title()} — {x['note'] or '(no note)'}" for x in entries]
            approved=lessons(self.db,style)
            text+=["","Approved chat lessons:"]+[f"#{x['id']} — {x['note']}" for x in approved] if approved else ["","No approved chat lessons yet."]
            self.set_text(self.memory_text,"\n".join(text))
        except Exception as e:self.set_text(self.memory_text,"Could not read memory: "+str(e))

def main():
    root=tk.Tk();ReviewRoom(root);root.mainloop()

if __name__=="__main__":main()
