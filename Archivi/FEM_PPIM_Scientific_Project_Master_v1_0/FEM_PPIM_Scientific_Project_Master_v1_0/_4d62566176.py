from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[1]
EXCLUDE={'manifests/repository_sha256.json'}
items=[]
for p in sorted(ROOT.rglob('*')):
    if p.is_file():
        rel=str(p.relative_to(ROOT))
        if rel in EXCLUDE or '/__pycache__/' in '/'+rel: continue
        items.append({'path':rel,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'size':p.stat().st_size})
out=ROOT/'manifests/repository_sha256.json'; out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps({'algorithm':'SHA-256','files':items},indent=2)+"\n")
print('hashed',len(items),'files')
