from __future__ import annotations
from pathlib import Path
import json, math
import numpy as np
from .controller import VALIDATION_IDS
from .endpoints import p95,hotspot_mask
from .io import read_json,write_json,sha256_file


def _relative_error(pred,actual,eps=1e-12):
    return abs(pred-actual)/max(abs(actual),eps)

def _corr(a,b):
    x=np.asarray(a,float).ravel(); y=np.asarray(b,float).ravel(); m=np.isfinite(x)&np.isfinite(y)
    if m.sum()<3 or np.std(x[m])==0 or np.std(y[m])==0: return float('nan')
    return float(np.corrcoef(x[m],y[m])[0,1])

def _dice(a,b):
    a=np.asarray(a,bool);b=np.asarray(b,bool);den=a.sum()+b.sum();return float(2*(a&b).sum()/den) if den else 1.0

def _jaccard(a,b):
    a=np.asarray(a,bool);b=np.asarray(b,bool);u=(a|b).sum();return float((a&b).sum()/u) if u else 1.0

def _voxel_centroid(mask):
    pts=np.argwhere(mask); return pts.mean(axis=0) if len(pts) else np.full(mask.ndim,np.nan)

def score_field(pred,actual):
    pred=np.asarray(pred,float); actual=np.asarray(actual,float)
    if pred.shape!=actual.shape: raise ValueError('shape mismatch')
    out={"p95_pred":p95(pred),"p95_actual":p95(actual)}; out['p95_relative_error']=_relative_error(out['p95_pred'],out['p95_actual']); out['spatial_correlation']=_corr(pred,actual)
    for frac in (0.05,0.10):
        pm=hotspot_mask(pred,frac);am=hotspot_mask(actual,frac);pc=_voxel_centroid(pm);ac=_voxel_centroid(am)
        out[f'top_{int(frac*100)}_dice']=_dice(pm,am);out[f'top_{int(frac*100)}_jaccard']=_jaccard(pm,am);out[f'top_{int(frac*100)}_centroid_distance_vox']=float(np.linalg.norm(pc-ac)) if np.all(np.isfinite(pc)) and np.all(np.isfinite(ac)) else float('nan')
    return out

def score_sealed_validation(root: Path,prediction_freeze: Path,out: Path,primary_error_max=0.15):
    root=Path(root); freeze=read_json(prediction_freeze)
    if freeze.get('status')!='PREDICTIONS_FROZEN_BEFORE_VALIDATION_OUTPUT_UNBLINDING': raise RuntimeError('invalid validation prediction freeze')
    report={"status":"VALIDATION_SCORED","prediction_freeze_sha256":sha256_file(prediction_freeze),"primary_internal_rule":{"median_p95_relative_error_max":primary_error_max},"fields":{},"per_run":{}}
    all_primary=[]
    for fname,entries in freeze['fields'].items():
        vals=[];report['fields'][fname]={}
        for rid in VALIDATION_IDS:
            pp=Path(entries[rid]['path']); ap=root/'runs'/rid/'derived'/'fields'/f'{fname}.npy'
            if not pp.exists(): raise FileNotFoundError(pp)
            if not ap.exists(): raise FileNotFoundError(ap)
            m=score_field(np.load(pp),np.load(ap)); report['fields'][fname][rid]=m; vals.append(m['p95_relative_error']); report['per_run'].setdefault(rid,{})[fname]=m
        med=float(np.median(vals)); report['fields'][fname]['median_p95_relative_error']=med
        if fname in ('AFS','MPS'): all_primary.extend(vals)
    report['primary_median_p95_relative_error']=float(np.median(all_primary)) if all_primary else float('nan')
    report['pass']=bool(report['primary_median_p95_relative_error']<=primary_error_max)
    report['gate_status']='PASS' if report['pass'] else 'FAIL_STOP_EXPAND_TRAINING'
    write_json(out,report);return report
