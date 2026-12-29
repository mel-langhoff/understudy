"""Alphonse's responsive, text-only desktop studio."""
import os,queue,sys,threading,time,traceback,webbrowser,json
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from PIL import Image,ImageTk
from .bridge import Bridge
from .local import Local
from .stage import status
from .personality import greeting,MOODS,respond
from .run60 import run60,MODES,PROTOCOL,protocol_for
from .academy import Academy,MATERIALS,STYLES
from .academy_ui import open_academy,open_refine
from .artistry import conflicts,feedback_contract
from .project import history,export
from .orchestrator import digest
from . import benchmark as bench
from .departments import makeup,casting_summary

def start(root,build=None):
    root=Path(root);output=root/"output/director60";ratings=output/"ratings.json";academy=Academy(root/"output/director-academy/academy.sqlite3")
    top=tk.Tk();top.title("Understudy | Alphonse - The Director 6.0");top.geometry("1220x850");top.minsize(1000,720)
    bg="#190f24";fg="#fbe4ed";pink="#ffb3d2";top.configure(bg=bg)
    style=ttk.Style(top);style.theme_use("clam")
    style.configure("TFrame",background=bg);style.configure("TLabel",background=bg,foreground=fg,font=("Segoe UI",10))
    style.configure("TButton",background="#55334f",foreground=fg,padding=6)
    style.configure("Pink.Horizontal.TProgressbar",background="#f39ac4",troughcolor="#382642")
    main=ttk.Frame(top,padding=18);main.pack(fill="both",expand=True);main.columnconfigure(1,weight=1);main.rowconfigure(0,weight=1)
    left=ttk.Frame(main,width=250);left.grid(row=0,column=0,sticky="ns",padx=(0,16))
    im=Image.open(Path(__file__).parent/"assets/alphonse.webp").convert("RGBA");im.thumbnail((245,270))
    avatar=ImageTk.PhotoImage(im);pic=tk.Label(left,image=avatar,bg=bg);pic.image=avatar;pic.pack()
    tk.Label(left,text="Alphonse",font=("Georgia",24,"bold"),fg=pink,bg=bg).pack()
    mood=tk.StringVar(value="Cheerful");ttk.Label(left,textvariable=mood).pack()
    words=tk.StringVar(value=greeting());tk.Label(left,textvariable=words,bg=bg,fg=fg,wraplength=240,justify="center",font=("Georgia",12,"italic")).pack(pady=10)
    body=ttk.Frame(main);body.grid(row=0,column=1,sticky="nsew");body.columnconfigure(1,weight=1);body.rowconfigure(10,weight=1)
    ttk.Label(body,text="The Director 6.0  |  Master of Fine Arts",font=("Georgia",20)).grid(row=0,column=0,columnspan=3,sticky="w",pady=(0,14))
    source=tk.StringVar();adapter=tk.StringVar(value="(active)");mode=tk.StringVar(value="Rehearsal")
    def choose():
        p=filedialog.askopenfilename(filetypes=[("Images","*.png *.jpg *.jpeg *.webp *.bmp *.tiff *.avif"),("All files","*.*")])
        if p:source.set(p);case_data[0]=None
    def label(row,t):ttk.Label(body,text=t).grid(row=row,column=0,sticky="nw",padx=(0,8),pady=5)
    label(1,"Source");ttk.Entry(body,textvariable=source).grid(row=1,column=1,sticky="ew");ttk.Button(body,text="Browse",command=choose).grid(row=1,column=2)
    label(2,"Direction");direction=tk.Text(body,height=4,wrap="word",bg="#30213b",fg=fg,insertbackground=fg,font=("Segoe UI",11));direction.grid(row=2,column=1,columnspan=2,sticky="ew")
    direction.insert("1.0","Create a bold two-tone engraving stencil. Preserve exact facial features, expression and composition. No invented details or speckles.")
    label(3,"Mode");ttk.Combobox(body,textvariable=mode,values=list(MODES),state="readonly").grid(row=3,column=1,sticky="ew")
    label(4,"FLUX adapter")
    combo=ttk.Combobox(body,textvariable=adapter,values=["(active)","(none)","(benchmark auto)"],state="readonly");combo.grid(row=4,column=1,sticky="ew")
    profile=tk.StringVar(value="portrait");plan=tk.BooleanVar(value=False);vision=tk.BooleanVar(value=True);remove=tk.BooleanVar(value=False)
    label(5,"Subject");ttk.Combobox(body,textvariable=profile,values=["portrait","animal","scene","general"],state="readonly").grid(row=5,column=1,sticky="ew")
    options=ttk.Frame(body);options.grid(row=6,column=0,columnspan=3,sticky="ew")
    for name,var in [("AI planning (slower)",plan),("AI visual critique",vision),("Remove background",remove)]:
        ttk.Checkbutton(options,text=name,variable=var).pack(side="left",padx=5)
    material=tk.StringVar(value="glass");artstyle=tk.StringVar(value="Icon");ref_images=tk.BooleanVar(value=False)
    academic=ttk.Frame(left);academic.pack(fill="x")
    for name,var,vals in [("Material",material,MATERIALS),("Art style",artstyle,STYLES)]:
        ttk.Label(academic,text=name).pack(anchor="w");ttk.Combobox(academic,textvariable=var,values=vals,state="readonly").pack(fill="x")
    ttk.Checkbutton(academic,text="Visual examples in critique",variable=ref_images).pack(anchor="w")
    stage=tk.StringVar(value="Ready");elapsed=tk.StringVar(value="00:00")
    ttk.Label(body,textvariable=stage).grid(row=7,column=0,columnspan=2,sticky="w",pady=(12,2));ttk.Label(body,textvariable=elapsed).grid(row=7,column=2,sticky="e")
    bar=ttk.Progressbar(body,maximum=5,value=0,style="Pink.Horizontal.TProgressbar");bar.grid(row=8,column=0,columnspan=3,sticky="ew")
    ttk.Label(body,text="Live sampler steps when reported; otherwise phase progress and elapsed time.").grid(row=9,column=0,columnspan=3,sticky="w")
    log=tk.Text(body,wrap="word",bg="#251933",fg=fg,relief="flat",height=9,state="disabled");log.grid(row=10,column=0,columnspan=3,sticky="nsew",pady=8)
    controls=ttk.Frame(body);controls.grid(row=11,column=0,columnspan=3,sticky="ew")
    q=queue.Queue();stop=threading.Event();busy=False;begun=0;last=None;b=None;case_data=[None];buttons=[];last_tail=""
    def append(msg):log.configure(state="normal");log.insert("end",str(msg)+"\n");log.see("end");log.configure(state="disabled")
    def launch(fn):
        nonlocal busy,begun,last_tail
        if busy:return
        busy=True;begun=time.monotonic();last_tail="";stop.clear();bar["value"]=0;stage.set("Starting…");append("Starting operation…")
        for button in buttons:button.configure(state="disabled")
        cancel_btn.configure(state="normal")
        def task():
            try:fn()
            except Exception as e:
                q.put(("event",("failed",str(e),0,5)))
                q.put(("log",traceback.format_exc()))
                output.mkdir(parents=True,exist_ok=True)
                (output/"last-error.txt").write_text(traceback.format_exc(),encoding="utf8")
            finally:q.put(("done",None))
        threading.Thread(target=task,daemon=False).start()
    def getbridge():
        nonlocal b
        if b is None:b=Bridge(root,build)
        return b
    def diagnose():
        def fn():
            bb=getbridge();q.put(("adapters",bb.adapter_ids()))
            for label,func in [("Gemma",Local().model),("ComfyUI idle",Local().idle),("Stage Manager",status),("Active Education adapter",bb.active_adapter),("Specialists",bb.inventory),("Casting Office",lambda:casting_summary(root.parent/"rehearsal/casting-office-data/registry.json"))]:
                try:q.put(("log",label+": "+str(func())))
                except Exception as e:q.put(("log",label+": "+str(e)))
            q.put(("event",("done","Local diagnostics finished.",5,5)))
        launch(fn)
    def generate(revision=False):
        path=Path(source.get());goal=direction.get("1.0","end").strip();m=mode.get();ad=adapter.get();data=case_data[0];pr=profile.get();pl=plan.get();vi=vision.get();rm=remove.get();parent=last if revision else None
        ma=material.get();sty=artstyle.get();ri=ref_images.get();seed=42
        if parent and path.is_file():
            prior=json.loads((parent/"director.json").read_text("utf8"))
            if digest(path)!=prior["source_sha256"]:messagebox.showerror("Revision","Choose the same original photograph first.");return
            goal=(prior["direction"]+" | Revision: "+goal)[:1500];seed=prior.get("seed",42)+1
        if not path.is_file():messagebox.showerror("Input","Choose a photograph first.");return
        if data and path.resolve()!=data["source"]:data=None
        warnings=conflicts(goal,pr)
        if warnings and not messagebox.askyesno("Check artist direction","\n".join(warnings)+"\nProceed anyway?"):return
        emotion,msg=respond(goal);mood.set(emotion);words.set(msg)
        def fn():
            bb=getbridge();s=status()
            if data and bench.sha(path)!=data["sha256"]:raise ValueError("Benchmark source changed after selection")
            if s.get("active") or s.get("recovery"):raise RuntimeError("Stage Manager has an active/recovery job. Finish it first.")
            chosen="" if ad=="(none)" else bb.active_adapter() if ad=="(active)" else ad
            if ad=="(benchmark auto)":
                chosen=None
                if data:
                    identities={k:bb.identity("flux",k) for k in bb.adapter_ids()}
                    chosen=bench.select(bench.read_ratings(ratings),data["category"],m,protocol_for(academy,ma,pr,sty,pl,vi,("birefnet",) if rm else (),0,seed,ri),identities,data["suite"])
                if chosen is None:chosen="";q.put(("log","No comparable rated benchmark yet; using base FLUX."))
                else:q.put(("log","Benchmark selected "+(chosen or "base FLUX")))
            q.put(("log","Selected FLUX adapter: "+(chosen or "base FLUX (no LoRA)")))
            meta={k:data[k] for k in ("id","category","suite")} if data else None
            folder,rec=run60(path,goal,bb,Local(),output,chosen,m,stop.is_set,lambda *args:q.put(("event",args)),meta,profile=pr,planning=pl,visual=vi,specialists=("birefnet",) if rm else (),seed=seed,parent=parent.name if parent else None,academy=academy,material=ma,style=sty,allow_conflict=bool(warnings),reference_images=ri)
            q.put(("result",(folder,rec)))
        launch(fn)
    def select_case():
        path=filedialog.askopenfilename(title="Choose Dress Rehearsal manifest.json",filetypes=[("JSON","*.json")])
        if not path:return
        try:
            rows=bench.cases(path);id=simpledialog.askstring("Case","Choose one case ID:\n"+", ".join(rows),parent=top)
            if id:
                r=bench.case(path,id.strip().upper());r["suite"]=bench.sha(path);case_data[0]=r;source.set(str(r["source"]))
                direction.delete("1.0","end");direction.insert("1.0","Create a faithful two-tone engraving. "+r["expected_behavior"]);append("Loaded verified benchmark "+r["id"])
        except Exception as e:messagebox.showerror("Benchmark",str(e))
    def rate():
        if not last:return
        n=simpledialog.askinteger("Artist rating","Rate this benchmark run (1 poor – 5 excellent)",minvalue=1,maxvalue=5,parent=top)
        if n:
            try:bench.save_rating(ratings,last/"director.json",n);append("Saved artist rating.")
            except Exception as e:messagebox.showerror("Rating",str(e))
    def review():
        if last and (last/"review.html").is_file():webbrowser.open((last/"review.html").resolve().as_uri())
    def open_results():
        output.mkdir(parents=True,exist_ok=True)
        if os.name=="nt":os.startfile(str(last or output))
        else:webbrowser.open((last or output).resolve().as_uri())
    def patch():
        src=Path(source.get())
        if not src.is_file():messagebox.showerror("Makeup","Choose original photograph first.");return
        base=filedialog.askopenfilename(title="Choose base stencil");donor=filedialog.askopenfilename(title="Choose donor stencil or face crop") if base else ""
        if not donor:return
        faces=simpledialog.askstring("Explicit face selection","Source, base, donor face numbers (1-based, e.g. 1,1,1)",parent=top)
        if not faces:return
        def fn():
            dest=output/("makeup-"+str(time.time_ns()));dest.parent.mkdir(parents=True,exist_ok=True)
            p=makeup(root.parent/"makeup_department",src,Path(base),Path(donor),[int(x.strip()) for x in faces.split(",")],dest)
            q.put(("log","Regional face refinement saved: "+str(p)));q.put(("event",("done","Inspect the new face patch. Original unchanged.",5,5)))
        launch(fn)
    def select_history():
        nonlocal last
        p=Path(source.get())
        if not p.is_file():return
        rows=history(output,digest(p))
        if not rows:messagebox.showinfo("History","No saved runs for this photo.");return
        ids=[str(i+1)+": "+r[0].name+"  "+r[1].get("status","") for i,r in enumerate(rows)]
        n=simpledialog.askinteger("History","Select a run number:\n"+"\n".join(ids[-20:]),minvalue=1,maxvalue=len(rows),parent=top)
        if n:last=rows[n-1][0];review()
    def undo():
        nonlocal last
        if not last:return
        d=json.loads((last/"director.json").read_text("utf8"));parent=d.get("parent")
        if parent and Path(parent).name==parent and (output/parent/"director.json").is_file():
            last=output/parent;review();append("Returned to prior run; no images removed.")
        else:messagebox.showinfo("Undo","No linked prior revision; use History.")
    def print_export():
        p=filedialog.askopenfilename(title="Choose approved stencil PNG",initialdir=last or output,filetypes=[("PNG","*.png")])
        if not p:return
        w=simpledialog.askfloat("Print width","Width in inches",initialvalue=4,minvalue=1,maxvalue=24,parent=top)
        if w is None:return
        h=simpledialog.askfloat("Print height","Height in inches",initialvalue=6,minvalue=1,maxvalue=24,parent=top)
        if h is None:return
        mirror=messagebox.askyesno("Mirror","Mirror for transfer?")
        dest=filedialog.asksaveasfilename(defaultextension=".pdf",filetypes=[("PDF","*.pdf"),("PNG","*.png")])
        if dest:
            try:export(p,dest,w,h,mirror);append("Exported "+dest)
            except Exception as e:messagebox.showerror("Export",str(e))
    def feedback():
        if not last:return
        try:
            rec=json.loads((last/"director.json").read_text("utf8"))
            rows=[c for a in rec["attempts"] for c in a["candidates"]]
            if not rows:raise ValueError("No candidates")
            idx=simpledialog.askinteger("Rate candidate","\n".join(f"{i+1}: {r['kind']}" for i,r in enumerate(rows)),minvalue=1,maxvalue=len(rows),parent=top)
            if idx is None:return
            score=simpledialog.askinteger("Artist rating","1–5",minvalue=1,maxvalue=5,parent=top)
            if score is None:return
            note=simpledialog.askstring("Feedback","What works or needs correction?",parent=top) or ""
            r=rows[idx-1];academy.feedback(rec["source_sha256"],feedback_contract(rec),r["kind"],score,note,r["sha256"])
            if note and messagebox.askyesno("Teach Alphonse","Save this as an explicit artistic rule for current material, subject and style?"):
                academy.rule(note[:500],rec.get("material","general"),rec.get("profile","general"),rec.get("style","general"))
            append("Artist candidate feedback saved. No model retraining.")
        except Exception as e:messagebox.showerror("Feedback",str(e))
    def workshop():
        p=filedialog.askopenfilename(title="Choose raw FLUX PNG (best for threshold adjustment) or binary stencil",initialdir=last or output,filetypes=[("Images","*.png *.jpg *.webp")])
        if p:open_refine(top,p)
    def cancel():
        stop.set();stage.set("Cancelling after current safe stage…");append("Cancellation requested. No external queue interruption or unrelated jobs killed.")
    def btn(text,cmd,track=True):
        x=ttk.Button(controls,text=text,command=cmd);x.pack(side="left",padx=2)
        if track:buttons.append(x)
        return x
    btn("Check setup",diagnose);btn("Direct stencil",generate);cancel_btn=btn("Cancel",cancel,False);cancel_btn.configure(state="disabled")
    btn("Benchmark case",select_case);btn("Rate",rate);btn("Face patch",patch);btn("Review",review,False);btn("Files",open_results,False)
    extra=ttk.Frame(body);extra.grid(row=12,column=0,columnspan=3,sticky="ew")
    for text,cmd in [("Revise with direction",lambda:generate(True)),("History",select_history),("Undo revision",undo),("Print export",print_export)]:
        x=ttk.Button(extra,text=text,command=cmd);x.pack(side="left",padx=2);buttons.append(x)
    education=ttk.Frame(body);education.grid(row=13,column=0,columnspan=3,sticky="ew")
    for name,cmd in [("Conservatory",lambda:open_academy(top,academy,material.get(),profile.get(),artstyle.get())),("Workshop",workshop),("Teach / rate candidate",feedback)]:
        x=ttk.Button(education,text=name,command=cmd);x.pack(side="left",padx=2);buttons.append(x)
    def poll():
        nonlocal busy,last,last_tail
        while not q.empty():
            kind,v=q.get()
            if kind=="event":
                phase,msg,n,total=v;stage.set(phase.title()+" • "+str(n)+" / "+str(total)+" phases");bar["value"]=max(float(bar["value"]),n)
                em,line=MOODS.get(phase,MOODS["ready"]);mood.set(em);words.set(line);append(msg)
            elif kind=="log":append(v)
            elif kind=="adapters":combo.configure(values=["(active)","(none)","(benchmark auto)"]+[x for x in v if x])
            elif kind=="result":
                last,rec=v;append("Saved: "+str(last));review()
            elif kind=="done":
                busy=False
                for button in buttons:button.configure(state="normal")
                cancel_btn.configure(state="disabled")
        if busy:
            seconds=int(time.monotonic()-begun);elapsed.set(f"{seconds//60:02d}:{seconds%60:02d}")
            # Real sampler progress scoped to the current take. Never estimate from elapsed time.
            try:
                progress=[p for p in output.glob("*/take-*/sampler.json") if p.stat().st_mtime>=time.time()-seconds-1]
                if progress and (stage.get().startswith("Generate") or stage.get().startswith("FLUX")):
                    d=json.loads(max(progress,key=lambda p:p.stat().st_mtime).read_text("utf8"))
                    stage.set(f"FLUX sampler step {d['value']} / {d['max']}" if str(d.get("node"))=="7" else f"FLUX node {d.get('node','unknown')} progress {d['value']} / {d['max']}")
                    bar["value"]=3+d["value"]/d["max"]
            except (OSError,ValueError,KeyError,ZeroDivisionError):pass
            # Display actual executor log tail, not simulated sampler percentages.
            if seconds%2==0:
                try:
                    logs=[p for p in output.glob("*/take-*.log") if p.stat().st_mtime>=time.time()-seconds-2]
                    if logs:
                        with max(logs,key=lambda p:p.stat().st_mtime).open("rb") as f:
                            f.seek(max(0,os.fstat(f.fileno()).st_size-400));line=f.read().decode("utf8","replace").strip().splitlines()[-1]
                        if line!=last_tail:last_tail=line;append("Worker: "+line)
                except (OSError,IndexError):pass
        top.after(200,poll)
    def close():
        if busy:messagebox.showinfo("Intermission","Cancel and wait for the current stage to return safely.")
        else:top.destroy()
    top.protocol("WM_DELETE_WINDOW",close);poll();top.after(150,diagnose);top.mainloop()
