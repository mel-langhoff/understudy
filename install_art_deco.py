from pathlib import Path

path = Path('understudy2/app.py')
old = 'from .theme import STYLE'
new = 'from .themes.art_deco import STYLE'
source = path.read_text(encoding='utf-8')
if new in source:
    print('Art Deco already enabled.')
elif source.count(old) == 1:
    path.write_text(source.replace(old, new), encoding='utf-8')
    print('Art Deco enabled. Original theme.py preserved.')
else:
    raise SystemExit('Expected theme import not found; app.py left unchanged.')
