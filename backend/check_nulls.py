import sys
from pathlib import Path

files = [
    "app.py",
    "ecovision_engine.py",
    "database.py",
    "run_health_check.py",
]

base = Path(__file__).resolve().parent
for f in files:
    p = base / f
    if not p.exists():
        print(f"MISSING: {p}")
        continue
    data = p.read_bytes()
    if b"\x00" in data:
        print(f"NULLS in {f}: count={data.count(b'\x00')}")
    else:
        print(f"OK: {f} no nulls, size={p.stat().st_size}")
