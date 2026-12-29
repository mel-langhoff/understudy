"""Download only missing models. Validate the whole file before publishing to cache."""
import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from .vision import CACHE,WEIGHTS,locate


def ensure():
    CACHE.mkdir(parents=True,exist_ok=True)
    for name,(url,expected) in WEIGHTS.items():
        try:
            print('Reusing',locate(name),flush=True)
            continue
        except FileNotFoundError:
            pass
        print('Fetching',name,flush=True)
        with NamedTemporaryFile(dir=CACHE,delete=False) as f:
            temp=Path(f.name)
        try:
            with urlopen('https://huggingface.co/'+url,timeout=90) as src,temp.open('wb') as dest:
                h=hashlib.sha256()
                while data:=src.read(1024*1024):
                    dest.write(data)
                    h.update(data)
                    print(f'\r{name}   {dest.tell()/1e6:.1f} MB',end='',flush=True)
                    if dest.tell()>130000000:
                        raise ValueError('Unexpected file length')
            if h.hexdigest()!=expected:
                raise ValueError(f'{name} failed SHA-256 check. Existing files preserved.')
            path=CACHE/name
            if path.exists():
                path.rename(CACHE/(temp.name+'-previous-'+name))
            temp.replace(path)
            print('  verified',flush=True)
        finally:
            temp.unlink(missing_ok=True)


if __name__=='__main__':
    ensure()
