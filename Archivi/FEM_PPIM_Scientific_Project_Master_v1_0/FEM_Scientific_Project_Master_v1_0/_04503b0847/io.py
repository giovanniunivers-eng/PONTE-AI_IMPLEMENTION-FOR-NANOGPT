from __future__ import annotations
from pathlib import Path
import json, hashlib

def read_json(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def write_json(path, obj):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(obj,indent=2)+"\n",encoding='utf-8')
def sha256_file(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
