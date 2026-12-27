"""Call recovered Backstage contracts, not the legacy resource-gated benchmark runner."""
import json, os, subprocess, sys, time
from pathlib import Path
from PIL import Image, ImageOps

EXTRA={"pidinet","bisenet","depth","sam"}
OFFLINE={"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1","HF_DATASETS_OFFLINE":"1",
         "HF_HUB_DISABLE_TELEMETRY":"1","PYTHONUTF8":"1","PYTHONUNBUFFERED":"1"}
def normalize(path,out):
    with Image.open(path) as im:
        if im.width*im.height>40_000_000:raise ValueError("Image exceeds 40 megapixels")
        im=ImageOps.exif_transpose(im).convert("RGBA")
        white=Image.new("RGBA",im.size,"white");white.alpha_composite(im)
        im=white.convert("RGB"); im.thumbnail((1600,1600)); im.save(out)

def build_for(root):
    base=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"Understudy"/"FullCast31"
    builds=[]
    for p in base.glob("build-311-*"):
        if (p/"root.txt").is_file() and (p/"fusion.py").is_file() and (p/"specialist.py").is_file():
            try:
                if Path((p/"root.txt").read_text("utf-8-sig").strip()).resolve()==root.resolve():builds.append(p)
            except OSError:pass
    return max(builds,key=lambda p:p.stat().st_mtime) if builds else None

class Bridge:
    def __init__(self,root,build=None):
        self.root=Path(root).resolve()
        self.build=Path(build).resolve() if build else build_for(self.root)
        sys.path.insert(0,str(self.root))
        from backstage_ensemble import contract, executor, preflight, registry
        from backstage_benchmark import artifacts, resources
        from backstage_benchmark.runner import lock
        from backstage2 import registry as legacy
        if Path(legacy.ROOT).resolve()!=self.root:raise RuntimeError("Imported Backstage from wrong directory")
        self.contract,self.executor,self.preflight,self.artifacts,self.resources=contract,executor,preflight,artifacts,resources
        self.lock=lambda:lock(self.root)
        self.registry=registry; self.legacy=legacy
        original=registry.py_for
        def py_for(engine,root):
            if engine in ("flux","sd") and (Path(root)/".venv/Scripts/python.exe").exists():
                return Path(root)/".venv/Scripts/python.exe"
            if engine in ("traditional","birefnet","dexined"):return Path(sys.executable).with_name("python.exe") if os.name=="nt" else Path(sys.executable)
            return original(engine,root)
        registry.py_for=py_for
        self.cache={}

    def inventory(self):
        ready={"traditional":"Pillow baseline"}
        for e in ("birefnet","dexined"):
            p=self.root/"models/backstage2"/self.legacy.ENGINES[e].filename
            if p.is_file():ready[e]=str(p)
        for e in self.registry.DRAWINGS:
            if self.registry.weight_for(e,self.root).is_file() and self.registry.py_for(e,self.root).is_file():
                ready[e]="Informative Drawings local files"
        if self.build and (self.build.parent/"specialists/Scripts/python.exe").is_file():
            for e in sorted(EXTRA):
                folder=self.build.parent/"weights"/e
                if folder.is_dir() and any(p.is_file() for p in folder.rglob("*")):ready[e]="Full Cast CPU assets"
        return ready

    def adapter_ids(self):
        folder=self.root.parent/"ComfyUI_windows_portable/ComfyUI/custom_nodes/understudy_education"
        ids=[""]
        if (folder/"icon_conversion.json").is_file():ids.append("icon")
        ids.extend(p.stem for p in sorted((folder/"adapters").glob("*.json")) if p.stem not in ids)
        return ids

    def active_adapter(self):
        p=self.legacy.COMFY/"custom_nodes/understudy_education/active_adapter.json"
        if not p.is_file():return ""
        key=json.loads(p.read_text("utf-8-sig"))["id"]
        if key not in self.adapter_ids():raise ValueError("Active Education adapter is not registered")
        return key

    def run(self,engine,source,out,opts=None):
        out=Path(out); log=out.with_suffix(".log")
        req=dict(engine=engine,source=str(source),original=str(source),root=str(self.root),out=str(out))
        if engine in EXTRA:
            if not self.build:raise RuntimeError("Full Cast 3.1.1 build not found")
            req.update(point=[.5,.5],mixes=[])
            p=log.with_suffix(".request.json");p.write_text(json.dumps(req),encoding="utf8")
            start=time.monotonic()
            with log.open("wb") as f:
                result=subprocess.run([str(self.build.parent/"specialists/Scripts/python.exe"),str(self.build/"specialist.py"),str(p)],
                     cwd=self.build,env={**os.environ,**OFFLINE},stdout=f,stderr=subprocess.STDOUT,timeout=1200)
            stats={"returncode":result.returncode,"seconds":time.monotonic()-start}
            pre={"backend":"Full Cast CPU specialist; files discovered, runtime not prequalified"}
        else:
            req["options"]=self.contract.validated(engine,opts or {},self.root)
            if engine=="flux":
                self.legacy.idle()
                p=self.legacy.COMFY/"models/diffusion_models"/self.legacy.FLUX
                self.legacy.tensor_header(p)
                pre={"backend":"Existing FLUX graph; loader validation and Education hash validation in worker","base_bytes":p.stat().st_size}
            else:pre=self.preflight.check(engine,req["options"],self.root,self.cache,True)
            if engine=="flux":
                # Same isolated environment and recovered worker, with a process-local single-job adapter.
                py=self.registry.py_for(engine,self.root)
                p=log.with_suffix(".request.json");p.write_text(json.dumps(req),encoding="utf8")
                start=time.monotonic()
                with log.open("wb") as f:
                    try:
                        result=subprocess.run([str(py),"-u",str(Path(__file__).with_name("single_flux.py")),str(p)],
                            cwd=self.root,env={**os.environ,**OFFLINE},stdout=f,stderr=subprocess.STDOUT,timeout=1800)
                        stats={"returncode":result.returncode,"seconds":time.monotonic()-start}
                    except subprocess.TimeoutExpired:
                        stats={"returncode":-1,"timed_out":True,"seconds":time.monotonic()-start}
            else:stats=self.executor.execute(req,log,self.root)
        failure=stats["returncode"] or stats.get("timed_out")
        if failure:
            error=f"{engine} worker failed: {log.read_text(encoding='utf8',errors='replace')[-1800:]}"
            # A worker timeout is not proof of Comfy cancellation. Recover only a
            # validated artifact from the recorded unique submission; never resubmit.
            if engine!="flux":raise RuntimeError(error)
            try:
                submission=json.loads((out/"submission.json").read_text("utf8"))
                plan=json.loads((out/"single-plan.json").read_text("utf8"))
                label=submission["label"]
                if not submission["prompt_id"] or len(plan["jobs"])!=1 or plan["jobs"][0]["label"]!=label or label not in ("A","B","F"):raise ValueError("Unverified submission")
                if req["options"].get("adapter") and (plan.get("education") or {}).get("adapter_id")!=req["options"]["adapter"]:raise ValueError("Unverified adapter")
                meta={"candidate":label+".png","education":plan.get("education"),"partial_worker_error":error}
                path=self.artifacts.safe_file(out,meta["candidate"])
                with Image.open(path) as im:im.verify()
                (out/"backstage2-result.json").write_text(json.dumps(meta),encoding="utf8")
            except Exception as exc:raise RuntimeError(error) from exc
        meta=json.loads((out/"backstage2-result.json").read_text(encoding="utf8"))
        path=self.artifacts.safe_file(out,meta["candidate"])
        info=self.artifacts.inspect_image(path)
        if engine!="flux" and info["uniform_luminance"]:raise ValueError("Blank/uniform result")
        if engine!="flux":
            with Image.open(source) as im:
                if (info["width"],info["height"])!=im.size:raise ValueError("Specialist output dimensions changed")
        row={"metadata":meta,"metrics":info,"preflight":pre,"execution":stats}
        if engine=="birefnet":
            mask=self.artifacts.safe_file(out,"mask.png")
            m=self.artifacts.inspect_image(mask)
            with Image.open(source) as im:
                if (m["width"],m["height"])!=im.size or m["uniform_luminance"]:raise ValueError("Invalid foreground mask")
            row["mask"]=str(mask)
        return path,row

    def hybrid(self,source,paths,out):
        if not self.build:raise RuntimeError("Full Cast 3.1.1 fusion not found")
        import importlib.util
        spec=importlib.util.spec_from_file_location("director_fullcast_fusion",self.build/"fusion.py")
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with Image.open(source) as im:photo=im.convert("RGB")
        maps={}
        for key,path in paths.items():
            with Image.open(path) as im:
                # Do not stretch a mismatched generative composition into alignment.
                if abs((im.width/im.height)/(photo.width/photo.height)-1)>.025:
                    raise ValueError("Hybrid skipped: mismatched aspect ratio")
                maps[key]=im.convert("RGB")
        out.mkdir()
        return [out/p for p in module.combine(photo,maps,{},out)]

    def identity(self,engine,adapter=""):
        from .cache45 import key
        if engine=="flux":
            comfy=self.root.parent/"ComfyUI_windows_portable/ComfyUI"
            files=[self.root/"stencil_lab/studio.py",self.root/"flux_audition.py",comfy/"models/diffusion_models"/self.legacy.FLUX]
            if adapter:
                folder=comfy/"custom_nodes/understudy_education"
                files.append(folder/("icon_conversion.json" if adapter=="icon" else f"adapters/{adapter}.json"))
                # Require explicit verified registry identity rather than assume an adapter ID maps to immutable bytes.
                import hashlib
                manifest=files[-1]
                if not manifest.is_file():return None
                try:
                    d=json.loads(manifest.read_text("utf8"))
                    expected=d.get("converted_name") or d.get("lora_name") or d.get("converted_file")
                    if not expected:return None
                    p=(comfy/"models/loras"/expected).resolve()
                    if not p.is_relative_to((comfy/"models/loras").resolve()):return None
                    files.append(p)
                except (ValueError,TypeError,OSError):return None
        elif engine in ("birefnet","dexined"):
            files=[self.root/"models/backstage2"/self.legacy.ENGINES[engine].filename,self.root/"backstage2/specialists.py"]
        elif engine=="traditional":files=[self.root/"backstage_benchmark/worker.py",self.root/"backstage2/specialists.py"]
        else:return None
        try:return key([(str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in files])
        except OSError:return None
