from pathlib import Path
import os, json, hashlib, sys
root=os.environ.get('VIVAPLUS_ROOT')
if not root:
    raise SystemExit('Set VIVAPLUS_ROOT first')
r=Path(root)
if not r.exists(): raise SystemExit(f'VIVAPLUS_ROOT does not exist: {r}')
patterns={
 'standing_male_main':['**/*50M-standing*.key','**/*50M*standing*.key'],
 'recommended_control':['**/*recommended*control*.k','**/vivaplus-recommended-control-cards.k'],
 'ids_metadata':['**/00_vivaplus_IDs.def'],
 'head_metadata':['**/10_head.def'],
 'kinematics_metadata':['**/91_kinematics.def'],
}
out={'root':str(r.resolve()),'matches':{}}
for key,pats in patterns.items():
    found=[]
    for pat in pats: found += [p for p in r.glob(pat) if p.is_file()]
    uniq=[]; seen=set()
    for p in found:
        rp=str(p.resolve())
        if rp not in seen: seen.add(rp); uniq.append(p)
    out['matches'][key]=[{'path':str(p.resolve()),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in uniq]
print(json.dumps(out,indent=2))
if not out['matches']['standing_male_main'] or not out['matches']['recommended_control']:
    sys.exit(2)
