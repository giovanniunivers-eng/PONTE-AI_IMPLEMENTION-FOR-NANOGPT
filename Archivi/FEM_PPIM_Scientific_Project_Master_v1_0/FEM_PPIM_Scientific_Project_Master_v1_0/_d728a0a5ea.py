import os,sys
from pathlib import Path
vars=['VIVAPLUS_ROOT','LSDYNA_BIN','BALL_MODEL_ROOT','FEBIO_BIN','BRAIN_MODEL_ROOT']
missing=[]
for v in vars:
    x=os.environ.get(v)
    ok=bool(x and Path(x).exists())
    print(f'{v}: {x!r} -> {"OK" if ok else "MISSING"}')
    if not ok: missing.append(v)
if missing: sys.exit(2)
