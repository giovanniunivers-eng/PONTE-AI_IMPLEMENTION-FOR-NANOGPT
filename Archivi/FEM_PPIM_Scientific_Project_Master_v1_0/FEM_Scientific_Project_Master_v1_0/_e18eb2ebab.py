from __future__ import annotations
from pathlib import Path
import json, math
from jsonschema import Draft202012Validator

CORE_IDS = tuple(f"C{i:02d}" for i in range(1, 37))
ANCHOR_IDS = tuple(f"A{i:02d}" for i in range(1, 7))
VALIDATION_IDS = tuple(f"V{i:02d}" for i in range(1, 7))
TRAINING_IDS = CORE_IDS + ANCHOR_IDS
ALL_IDS = TRAINING_IDS + VALIDATION_IDS


def validate_run_inputs(root: Path):
    schema=json.loads((root/'schemas/run_input.schema.json').read_text())
    v=Draft202012Validator(schema); errors=[]; ids=[]
    for p in sorted((root/'runs').glob('*/input.json')):
        d=json.loads(p.read_text()); ids.append(d['run_id'])
        if p.parent.name != d['run_id']:
            errors.append(f"{p}: directory/run_id mismatch")
        for e in v.iter_errors(d): errors.append(f"{p}: {e.message}")
        vec=d['impact_geometry']['direction_unit_vector']
        n=math.sqrt(sum(float(x)**2 for x in vec))
        if abs(n-1)>1e-6: errors.append(f"{p}: direction norm {n}")
        rid=d['run_id']
        if rid in VALIDATION_IDS and d['training_use']!='SEALED_VALIDATION': errors.append(f"{p}: validation seal broken")
        if rid in TRAINING_IDS and d['training_use']!='TRAIN': errors.append(f"{p}: training label unexpected")
        if rid not in ALL_IDS: errors.append(f"{p}: unknown run ID")
    if len(ids)!=48: errors.append(f"expected 48 runs, found {len(ids)}")
    if len(set(ids))!=len(ids): errors.append('duplicate run IDs')
    missing=sorted(set(ALL_IDS)-set(ids)); extra=sorted(set(ids)-set(ALL_IDS))
    if missing: errors.append('missing run IDs: '+','.join(missing))
    if extra: errors.append('unexpected run IDs: '+','.join(extra))
    return errors


def unresolved_lock_fields(obj, prefix=''):
    out=[]
    if isinstance(obj,dict):
        for k,v in obj.items(): out+=unresolved_lock_fields(v, f'{prefix}.{k}' if prefix else k)
    elif isinstance(obj,list):
        for i,v in enumerate(obj): out+=unresolved_lock_fields(v,f'{prefix}[{i}]')
    elif isinstance(obj,str) and ('TBD' in obj or obj.startswith('LOCK_')): out.append(prefix)
    return out
