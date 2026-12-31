import sys
import site
from pathlib import Path

paths = site.getsitepackages()
print('site-packages paths:', paths)
bad = []
for p in paths:
    p = Path(p)
    if not p.exists():
        continue
    for py in p.rglob('*.py'):
        try:
            data = py.read_bytes()
        except Exception:
            continue
        if b'\x00' in data:
            bad.append((str(py), data.count(b'\x00')))

print(f'Found {len(bad)} files with null bytes')
for f, c in bad[:50]:
    print(c, f)
