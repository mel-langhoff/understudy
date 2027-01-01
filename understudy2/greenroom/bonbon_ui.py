"""Bonbon presentation helpers; all original chat and tool handlers remain in place."""
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
import sqlite3
BG="#fff8eb"; PANEL="#f5e8ee"; CHAT="#ffffff"; TEXT="#472335"
GOLD="#89622c"; PINK="#9c2148"; MUTED="#765765"; ACCENT="#b51d43"; DARK="#eee3f6"

class ScrollBody(tk.Frame):
    """Canvas viewport with two-axis overflow; wheel never steals text/list scrolling."""
    def __init__(self,parent,bg=BG,fit_height=False,min_width=0,min_height=0):
        super().__init__(parent,bg=bg)
        self.fit_height=fit_height;self.min_width=min_width;self.min_height=min_height
        self.canvas=tk.Canvas(self,bg=bg,highlightthickness=0,borderwidth=0)
        v=ttk.Scrollbar(self,orient="vertical",command=self.canvas.yview)
        h=ttk.Scrollbar(self,orient="horizontal",command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=v.set,xscrollcommand=h.set)
        self.canvas.grid(row=0,column=0,sticky="nsew");v.grid(row=0,column=1,sticky="ns")
        h.grid(row=1,column=0,sticky="ew")
        self.grid_rowconfigure(0,weight=1);self.grid_columnconfigure(0,weight=1)
        self.body=tk.Frame(self.canvas,bg=bg)
        self.item=self.canvas.create_window(0,0,window=self.body,anchor="nw")
        self.canvas.bind("<Configure>",self.resize);self.body.bind("<Configure>",self.resize)
        self.canvas.bind("<MouseWheel>",self.wheel);self.body.bind("<MouseWheel>",self.wheel)
        self.canvas.bind("<Button-4>",lambda e:self.canvas.yview_scroll(-3,"units"))
        self.canvas.bind("<Button-5>",lambda e:self.canvas.yview_scroll(3,"units"))
    def resize(self,event=None):
        width=max(self.canvas.winfo_width(),self.min_width,self.body.winfo_reqwidth())
        height=max(self.min_height,self.body.winfo_reqheight(),self.canvas.winfo_height() if self.fit_height else 0)
        if (int(float(self.canvas.itemcget(self.item,"width"))),int(float(self.canvas.itemcget(self.item,"height"))))!=(width,height):
            self.canvas.itemconfigure(self.item,width=width,height=height)
        self.canvas.configure(scrollregion=(0,0,width,height))
    def wheel(self,event):
        self.canvas.yview_scroll(-int(event.delta/120)*3,"units");return "break"

def panel(root,col,bg,*,minimum=0,fit_height=False):
    shell=ScrollBody(root,bg,fit_height=fit_height,min_width=minimum)
    shell.grid(row=0,column=col,sticky="nsew",padx=(2,2),pady=4)
    return shell.body

def popup(root,title,description):
    win=tk.Toplevel(root);win.title(title);win.configure(bg=BG);win.transient(root)
    win.geometry(f"{min(720,root.winfo_screenwidth()-60)}x{min(650,root.winfo_screenheight()-100)}")
    shell=ScrollBody(win,BG,fit_height=True);shell.pack(fill="both",expand=True)
    w=shell.body
    # Existing panel handlers resize their own window and use the frame as a dialog parent.
    w.geometry=lambda geometry: win.geometry(geometry)
    ttk.Label(w,text=title,font=("Georgia",20,"bold"),foreground=ACCENT).pack(anchor="w",padx=16,pady=(16,6))
    ttk.Label(w,text=description,wraplength=475,justify="left").pack(fill="x",padx=16,pady=(0,12))
    w.window=win
    return w

def theme(root):
    style=ttk.Style(root);style.theme_use("clam")
    style.configure(".",font=("Segoe UI",10),background=BG,foreground=TEXT)
    style.configure("TButton",font=("Segoe UI",10,"bold"),padding=(10,7),background=PANEL,foreground=TEXT,bordercolor="#d4afc0",lightcolor="#fff8ff",darkcolor="#bd91a8",relief="raised")
    style.map("TButton",background=[("disabled","#e9dfe3"),("pressed","#d6b5cf"),("active","#f1ccda")],foreground=[("disabled","#8b7882")])
    style.configure("Accent.TButton",background=ACCENT,foreground="#ffffff",bordercolor="#871433",lightcolor="#e989a0",darkcolor="#741833")
    style.map("Accent.TButton",background=[("disabled","#d8a8b6"),("pressed","#7d1735"),("active","#cf365b")],foreground=[("disabled","#ffffff")])
    style.configure("TCombobox",fieldbackground=CHAT,foreground=TEXT,background=PANEL,arrowcolor=ACCENT,padding=5)
    style.map("TCombobox",fieldbackground=[("readonly",CHAT)],foreground=[("readonly",TEXT)])
    style.configure("Treeview",background=CHAT,fieldbackground=CHAT,foreground=TEXT,rowheight=30)
    style.configure("Treeview.Heading",background=DARK,foreground=TEXT)
    style.map("Treeview",background=[("selected",ACCENT)],foreground=[("selected","white")])
    style.configure("TNotebook.Tab",padding=(12,7),background=DARK)
    style.map("TNotebook.Tab",background=[("selected",PANEL)],foreground=[("selected",ACCENT)])
    style.configure("Horizontal.TProgressbar",background=ACCENT,troughcolor=DARK)
    root.option_add("*TCombobox*Listbox.background",CHAT)
    root.option_add("*TCombobox*Listbox.foreground",TEXT)

def open_preferences(root,backstage):
    """Explicit owner, evidence, status and history; no invented model preferences."""
    folder=Path(backstage)/"alphonse-bonbon";folder.mkdir(parents=True,exist_ok=True)
    db=folder/"preferences.sqlite3"
    def execute(sql,args=()):
        with sqlite3.connect(db) as conn:
            return conn.execute(sql,args).fetchall()
    execute("""CREATE TABLE IF NOT EXISTS preferences (id INTEGER PRIMARY KEY, owner TEXT NOT NULL, claim TEXT NOT NULL, evidence TEXT NOT NULL, status TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP)""")
    w=popup(root,"Preferences & opinions","Record Mel's preferences separately from Alphonse's proposed recommendations. A recommendation is not an approved rule and is never injected into the model automatically.")
    form=ttk.Frame(w,padding=12);form.pack(fill="x")
    owner=tk.StringVar(value="Mel");state=tk.StringVar(value="Confirmed")
    ttk.Label(form,text="Whose preference?").pack(anchor="w");ttk.Combobox(form,state="readonly",values=("Mel","Alphonse"),textvariable=owner).pack(fill="x",pady=(2,8))
    ttk.Label(form,text="Preference or opinion").pack(anchor="w");claim=tk.Text(form,height=3,wrap="word");claim.pack(fill="x",pady=(2,8))
    ttk.Label(form,text="Evidence / source / experiment ID").pack(anchor="w");evidence=tk.Text(form,height=3,wrap="word");evidence.pack(fill="x",pady=(2,8))
    ttk.Label(form,text="Status").pack(anchor="w");ttk.Combobox(form,state="readonly",values=("Confirmed","Provisional","Rejected","Revised"),textvariable=state).pack(fill="x")
    log=tk.Text(w,height=14,wrap="word",bg=CHAT,fg=TEXT,state="disabled")
    def reload():
        log.config(state="normal");log.delete("1.0","end")
        for i,o,c,e,s,t in execute("SELECT id,owner,claim,evidence,status,created FROM preferences ORDER BY id DESC"):
            log.insert("end",f"#{i} • {o} • {s} • {t} UTC\n{c}\nEvidence: {e}\n\n")
        log.config(state="disabled")
    def save():
        c=claim.get("1.0","end-1c").strip();e=evidence.get("1.0","end-1c").strip()
        if not c or not e:return messagebox.showinfo("Evidence required","Enter a preference and its evidence or source.",parent=w)
        if owner.get()=="Alphonse" and state.get()=="Confirmed":return messagebox.showinfo("Review first","Record Al's proposed opinion as Provisional. Confirmed entries are reserved for your explicit preferences.",parent=w)
        execute("INSERT INTO preferences(owner,claim,evidence,status) VALUES(?,?,?,?)",(owner.get(),c,e,state.get()))
        claim.delete("1.0","end");evidence.delete("1.0","end");reload()
    ttk.Button(form,text="Save preference",style="Accent.TButton",command=save).pack(fill="x",pady=8)
    # Text belongs to w; use a separate scrollbar in the same parent.
    sb=ttk.Scrollbar(w,command=log.yview);log.configure(yscrollcommand=sb.set)
    sb.pack(side="right",fill="y");log.pack(fill="both",expand=True,padx=12,pady=8)
    reload()
