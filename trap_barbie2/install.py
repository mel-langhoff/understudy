from pathlib import Path
import ast,datetime,shutil,re
HERE=Path(__file__).resolve().parent

def install(root):
    base=root/'understudy2'; theme=base/'themes'; app=base/'app.py'; style=theme/'george_foreman.py'
    s=app.read_text(encoding='utf8'); t=style.read_text(encoding='utf8')
    if '# TRAP_BARBIE_BANNER' not in s:
        anchor='        v.addWidget(header)'
        if anchor not in s: raise RuntimeError('Unsupported header layout; no files changed')
        s=s.replace(anchor,'''        # TRAP_BARBIE_BANNER
        from .themes.trap_banner import TrapBanner
        self.trap_banner = TrapBanner()
        v.addWidget(self.trap_banner)
'''+anchor,1)
        anchor='        self.brand_wordmark.setVisible(has_mark)'
        if anchor not in s: raise RuntimeError('Unsupported theme refresh; no files changed')
        s=s.replace(anchor,'''        self.trap_banner.setVisible(iced)
        self.brand_logo.setVisible(not iced)
        self.brand_wordmark.setVisible(False)''',1)
    s=s.replace('George Foreman','Trap Barbie').replace('if "--george-foreman" in sys.argv:', 'if "--george-foreman" in sys.argv or "--trap-barbie" in sys.argv:')
    t=t.split('\n# TRAP_BARBIE_V2\n')[0]+ '\n# TRAP_BARBIE_V2\nSTYLE += '+repr((HERE/'skin.qss').read_text(encoding='utf8'))+'.replace("@ASSET@", (Path(__file__).parent / "graphics").as_posix())\n'
    changes={app:s.encode(),style:t.encode(),theme/'trap_banner.py':(HERE/'trap_banner.py').read_bytes()}
    for p in HERE.glob('*.png'): changes[theme/'graphics'/p.name]=p.read_bytes()
    for p,data in changes.items():
        if p.suffix=='.py': ast.parse(data)
    backup=root/('trap-barbie-v2-backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'));backup.mkdir()
    for p in changes:
        if p.exists(): dest=backup/p.relative_to(root);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
    try:
        for p,data in changes.items(): p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    except Exception:
        for p in changes:
            old=backup/p.relative_to(root)
            if old.exists(): shutil.copy2(old,p)
            elif p.exists(): p.unlink()
        raise
    print('Trap Barbie concept skin installed. Backup:',backup)
if __name__=='__main__': install(Path.cwd())
