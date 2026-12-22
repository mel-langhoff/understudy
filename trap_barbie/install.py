from pathlib import Path
import re, shutil, datetime, ast
ROOT=Path.cwd(); HERE=Path(__file__).resolve().parent

def plan(root):
    base=root/'understudy2'; themes=base/'themes'; changes={}
    for name in ('appearance.py','george_foreman.py','iced_studio.py'):
        p=themes/name; s=p.read_text(encoding='utf-8'); s=s.replace('George Foreman','Trap Barbie')
        for a,b in {'#20132E':'#290D20','#261D40':'#3D0627','#483150':'#590B37','#352143':'#390A29','#281936':'#290D20','#392A42':'#3B142D','#100610':'#10090F','#18091A':'#21091A','#70496B':'#A51A65','#36103E':'#510B32','#79266D':'#A81768'}.items(): s=s.replace(a,b)
        if name=='george_foreman.py': s+='\nSTYLE += '+repr((HERE/'trap.qss').read_text(encoding='utf-8'))+'\n'
        ast.parse(s); changes[p]=s.encode('utf-8')
    p=base/'app.py'; s=p.read_text(encoding='utf-8'); s=s.replace('George Foreman','Trap Barbie'); s=s.replace('if "--george-foreman" in sys.argv:', 'if "--george-foreman" in sys.argv or "--trap-barbie" in sys.argv:'); ast.parse(s); changes[p]=s.encode('utf-8')
    for name in ('wordmark.png','diamond.png'): changes[themes/'graphics'/name]=(HERE/name).read_bytes()
    return changes

def install(root):
    changes=plan(root); backup=root/('trap-barbie-backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')); backup.mkdir()
    for p in changes:
        if p.exists(): dest=backup/p.relative_to(root); dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,dest)
    try:
        for p,data in changes.items(): p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(data)
    except Exception:
        for p in changes:
            old=backup/p.relative_to(root)
            if old.exists(): shutil.copy2(old,p)
            elif p.exists(): p.unlink()
        raise
    print('Trap Barbie installed. Backup:',backup)
if __name__=='__main__': install(ROOT)
