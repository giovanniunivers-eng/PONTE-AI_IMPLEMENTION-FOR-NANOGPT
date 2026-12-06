from __future__ import annotations
from pathlib import Path
from .controller import select_runs,ensure_training_only,VALIDATION_IDS,load_run_input
from .io import read_json
from .stage_a import LSDynaVivaPlusAdapter
from .stage_b import FEBioBrainAdapter


def _lock(root:Path,lock_path:Path|None):
    p=Path(lock_path) if lock_path else Path(root)/'configs/model_lock.locked.json'
    if not p.exists(): raise RuntimeError(f'locked model file missing: {p}')
    obj=read_json(p)
    if obj.get('status')!='LOCKED': raise RuntimeError('model lock status is not LOCKED')
    return obj

def _validation_execution_guard(root:Path,run_ids):
    if set(run_ids)&set(VALIDATION_IDS):
        f=Path(root)/'sealed_validation_predictions'/'validation_prediction_freeze.json'
        if not f.exists(): raise RuntimeError('validation execution blocked: validation predictions are not frozen')

def prepare_stage_a(root:Path,kind='training',lock_path=None,dry_run=True):
    root=Path(root);ids=select_runs(kind)
    if kind=='training': ensure_training_only(ids)
    lock=_lock(root,lock_path);a=LSDynaVivaPlusAdapter();out={}
    for rid in ids: out[rid]=str(a.prepare_case(root/'runs'/rid,load_run_input(root,rid),lock,dry_run=dry_run))
    return out

def execute_stage_a(root:Path,kind='training',lock_path=None,dry_run=True):
    root=Path(root);ids=select_runs(kind)
    if kind=='training': ensure_training_only(ids)
    if not dry_run:_validation_execution_guard(root,ids)
    _lock(root,lock_path);a=LSDynaVivaPlusAdapter();return {rid:a.execute(root/'runs'/rid,dry_run=dry_run) for rid in ids}

def prepare_stage_b(root:Path,kind='training',lock_path=None,dry_run=True):
    root=Path(root);ids=select_runs(kind)
    if kind=='training': ensure_training_only(ids)
    lock=_lock(root,lock_path);a=FEBioBrainAdapter();out={}
    for rid in ids:
        k=root/'runs'/rid/'derived'/'head_kinematics.csv'
        out[rid]=str(a.prepare_case(root/'runs'/rid,k,lock,dry_run=dry_run))
    return out

def execute_stage_b(root:Path,kind='training',lock_path=None,dry_run=True):
    root=Path(root);ids=select_runs(kind)
    if kind=='training': ensure_training_only(ids)
    if not dry_run:_validation_execution_guard(root,ids)
    _lock(root,lock_path);a=FEBioBrainAdapter();return {rid:a.execute(root/'runs'/rid,dry_run=dry_run) for rid in ids}
