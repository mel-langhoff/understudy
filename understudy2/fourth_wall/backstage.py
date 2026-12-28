"""Optional local Backstage bridge. No FLUX calls unless explicitly selected."""
from pathlib import Path
import tempfile
import subprocess
import json
import time
from PIL import Image

ROOT=Path(__file__).resolve().parents[3]/'backstage'


def render(source, report, root=ROOT):
    interpreter=root/'.venv'/'Scripts'/'python.exe'
    script=root/'understudy_generate.py'
    if not interpreter.exists() or not script.exists():
        raise FileNotFoundError('Backstage bridge missing. Choose Local contours or install backstage/understudy_generate.py with its virtual environment.')
    with tempfile.TemporaryDirectory() as folder:
        work=Path(folder)
        source.save(work/'source.png')
        request=work/'request.json'
        request.write_text(json.dumps(dict(mode='manual',references=[],instructions=
            'Preserve exact original framing, scale, silhouette and positions for aligned overlays. Keep text and symbols unchanged.')),encoding='utf8')
        with (work/'log').open('w',encoding='utf8') as log:
            proc=subprocess.Popen([str(interpreter),'-u',str(script),'--request',str(request)],
                cwd=root,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            start=time.monotonic()
            try:
                while proc.poll() is None:
                    elapsed=int(time.monotonic()-start)
                    report(88,f'Backstage · waiting for local FLUX · {elapsed}s')
                    if elapsed>900:
                        raise TimeoutError('Backstage exceeded 15 minutes. Check ComfyUI.')
                    time.sleep(.4)
            finally:
                if proc.poll() is None:
                    (work/'cancel').touch()
                    try:
                        proc.wait(4)
                    except subprocess.TimeoutExpired:
                        proc.terminate()
                        proc.wait()
        if proc.returncode or not (work/'result.png').is_file():
            info=(work/'log').read_text(encoding='utf8',errors='replace')[-500:]
            raise RuntimeError('Check local ComfyUI and Backstage. '+info)
        with Image.open(work/'result.png') as image:
            return image.convert('RGB')
