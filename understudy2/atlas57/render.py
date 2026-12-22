"""Local, single-session worker. Positive IDs are poster looks, negative IDs are mobile plates."""
import json
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
from PIL import Image

HERE = Path(__file__).resolve().parent
NAMES = (HERE/'names.txt').read_text('utf8').splitlines()
MONO = json.loads((HERE/'mono.json').read_text('utf8'))
def label(i):
    return f'{i:02}  {NAMES[i-1]}' if i>0 else f'B{-i:02}  {MONO[-i-1][0]}'

def java():
    base=Path(os.getenv('ProgramFiles','C:/Program Files'))/'Android'
    choices=[base/n/'jbr/bin/java.exe' for n in ('Android Studio1','Android Studio')]
    if os.getenv('JAVA_HOME'):
        choices.append(Path(os.environ['JAVA_HOME'])/'bin'/('java.exe' if os.name=='nt' else 'java'))
    return next((str(p) for p in choices if p.is_file()),None) or shutil.which('java') or 'java'

class Engine:
    def __init__(self,source):
        self.source=source
        self.length=None
        self.log=tempfile.TemporaryFile()
        self.proc=subprocess.Popen([java(),'-Xmx512m','-Djava.awt.headless=true','-cp',str(HERE/'engine.jar'),
            'art.understudyitstechnically.mobile.Atlas'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=self.log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    def draw(self,i,length=2000):
        if not 1<=abs(i)<=57 or length not in (320,2000):
            raise ValueError('Unknown atlas print or size')
        try:
            if self.length!=length:
                im=self.source.copy()
                im.thumbnail((length,length),Image.Resampling.LANCZOS)
                rgba=im.convert('RGBA')
                rgb=Image.new('RGB',im.size,'white')
                rgb.paste(rgba,mask=rgba.getchannel('A'))
                self.size=rgb.size
                self.proc.stdin.write(struct.pack('>BII',0,*self.size)+rgb.tobytes())
                self.length=length
            self.proc.stdin.write(struct.pack('b',i))
            self.proc.stdin.flush()
            n=self.size[0]*self.size[1]*3
            data=self.proc.stdout.read(n)
            if len(data)!=n: raise EOFError()
            return Image.frombytes('RGB',self.size,data)
        except (EOFError,BrokenPipeError,OSError) as e:
            self.log.seek(0)
            raise RuntimeError('Local renderer stopped. Check Java 17 or newer. '+self.log.read(800).decode(errors='replace')) from e
    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait()
        self.proc.stdin.close()
        self.proc.stdout.close()
        self.log.close()

def pack(worker,ids,path,progress,stop):
    with tempfile.NamedTemporaryFile(dir=Path(path).parent,delete=False) as f:
        tmp=Path(f.name)
    try:
        with ZipFile(tmp,'w') as z:
            for j,i in enumerate(ids,1):
                if stop.is_set():return False
                b=BytesIO()
                worker.draw(i).save(b,'PNG',compress_level=2)
                z.writestr(label(i).replace('  ','-')+'.png',b.getvalue())
                progress(j)
        if stop.is_set():return False
        os.replace(tmp,path)
        return True
    finally:
        tmp.unlink(missing_ok=True)
