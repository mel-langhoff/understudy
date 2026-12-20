"""Split a photo's visible strokes into relative depth bands for Backstage."""
from pathlib import Path
import hashlib,base64,io,json,tempfile,webbrowser,sys,os
import numpy as np
from PIL import Image, ImageOps,ImageFilter
ROOT=Path(__file__).resolve().parent
URL='https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx'
SHA='afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c'
def weights():
    from urllib.request import urlopen
    p=ROOT/'depth-small.onnx'
    def valid(path):
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()==SHA
    if p.exists() and valid(p):return p
    print('Getting 99.1 MB Depth Anything V2 Small from Hugging Face...',flush=True)
    with urlopen(URL,timeout=120) as response,tempfile.NamedTemporaryFile(dir=ROOT,delete=False) as f:
        tmp=Path(f.name)
        while chunk:=response.read(1024*1024):
            f.write(chunk)
            print(f'{f.tell()/1e6:.0f} MB',end='\r',flush=True)
    if not valid(tmp):
        tmp.unlink()
        raise ValueError('Model checksum mismatch. Download discarded.')
    tmp.replace(p)
    return p

def predict(im,session,depth):
    node=session.get_inputs()[0]
    h,w=node.shape[-2:]
    if not all(isinstance(n,int) and n>0 for n in (h,w)):
        unit=14 if depth else 32
        ratio=min(518/min(im.size),840/max(im.size)) if depth else 768/max(im.size)
        w,h=[max(unit*4,round(d*ratio/unit)*unit) for d in im.size]
    x=np.asarray(im.resize((w,h),Image.Resampling.BICUBIC),dtype='float32')/255
    if depth:
        x-=[.485,.456,.406]
        x/=[.229,.224,.225]
    x=np.ascontiguousarray(x.transpose(2,0,1)[None])
    y=np.squeeze(session.run(None,{node.name:x})[0])
    if y.ndim!=2 or not np.isfinite(y).all():raise ValueError('Invalid model output')
    return np.asarray(Image.fromarray(y.astype('float32')).resize(im.size,Image.Resampling.BILINEAR))

def divide(ink,z,n):
    if ink.sum()<20:raise ValueError('Too little linework. Try a more detailed photograph.')
    lo,hi=np.percentile(z,[1,99])
    if hi<=lo:lo,hi=z.min(),z.max()
    if hi<=lo:raise ValueError('No depth variation detected.')
    gray=Image.fromarray(np.clip(255*(z-lo)/(hi-lo),0,255).astype('uint8'))
    # Favor the nearer surface along object boundaries.
    smooth=np.asarray(gray.filter(ImageFilter.GaussianBlur(2)).filter(ImageFilter.MaxFilter(5)))
    q=np.quantile(smooth[ink],np.arange(1,n)/n)
    labels=n-1-np.searchsorted(q,smooth,side='right')
    return gray,[ink & (labels==i) for i in range(n)]

def write(out,masks):
    panes=[]
    for i,m in enumerate(masks,1):
        tile=Image.fromarray(m.astype('uint8')*255)
        alpha=Image.new('L',(800,1200) if tile.height>=tile.width else (1200,800))
        alpha.paste(tile,((alpha.width-tile.width)//2,(alpha.height-tile.height)//2))
        img=Image.new('RGBA',alpha.size,'white');img.putalpha(alpha)
        buf=io.BytesIO();img.save(buf,'PNG')
        panes.append('data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode())
        ImageOps.invert(alpha).save(out/f'pane-{i}.png')
        if not m.any():print('Empty pane',i,'- try fewer layers.')
    data=dict(size='4,6' if alpha.height>alpha.width else '6,4',panes=panes,gap='.125',tint='#b092eb',mirror=False,angle=-18)
    raw=json.dumps(data)
    (out/'Backstage.json').write_text(raw)
    page=(ROOT/'editor.html').read_text(encoding='utf8')
    marker=';demo()\n</script>'
    assert marker in page
    init=""";(async()=>{const d=PROJECT;
    W=d.size==='4,6'?800:1200;H=W===800?1200:800;
    for(const url of d.panes){let im=await image(url);let c=pane();c.getContext('2d').drawImage(im,0,0);layers.push(c)}
    for(let id of ['size','gap','tint','angle'])$(id).value=d[id];
    setMode('view');refresh()})().catch(e=>alert(e.message))
    </script>"""
    (out/'Open-Backstage.html').write_text(page.replace(marker,init.replace('PROJECT',raw)),encoding='utf8')

def main():
    from tkinter import Tk,filedialog,simpledialog
    import onnxruntime as ort
    app=Tk();app.withdraw()
    path=filedialog.askopenfilename(title='Choose a photo with foreground and background',filetypes=[('Photo','*.jpg *.jpeg *.png *.webp')])
    if not path:return
    n=simpledialog.askinteger('Backstage','Number of panes (2 to 10)',initialvalue=5,minvalue=2,maxvalue=10)
    if not n:return
    app.destroy()
    with Image.open(path) as src:
        a=ImageOps.exif_transpose(src).convert('RGBA')
    a.thumbnail((752,1128) if a.height>=a.width else (1128,752),Image.Resampling.LANCZOS)
    im=Image.new('RGB',a.size,'white');im.paste(a,mask=a.getchannel('A'))
    def run(p,depth):
        print('Running',p.name,flush=True)
        return predict(im,ort.InferenceSession(str(p),providers=['CPUExecutionProvider']),depth)
    z=run(weights(),True)
    paths=[d/'models'/'contour.onnx' for d in [ROOT,ROOT.parent,ROOT.parent.parent,Path.cwd()]]
    model=next((p for p in paths if p.is_file()),None)
    if model:
        ink=run(model,False)<.60
    else:
        print('No contour.onnx found. Using basic contrast lines.')
        g=im.convert('L').filter(ImageFilter.GaussianBlur(1))
        ink=np.asarray(g.filter(ImageFilter.GaussianBlur(4)),float)-np.asarray(g)>9
    gray,masks=divide(ink,z,n)
    out=Path(tempfile.mkdtemp(prefix='depth-',dir=ROOT))
    gray.save(out/'depth-near-is-white.png')
    write(out,masks)
    print('Saved',out)
    webbrowser.open((out/'Open-Backstage.html').as_uri())
if __name__=='__main__':main()
