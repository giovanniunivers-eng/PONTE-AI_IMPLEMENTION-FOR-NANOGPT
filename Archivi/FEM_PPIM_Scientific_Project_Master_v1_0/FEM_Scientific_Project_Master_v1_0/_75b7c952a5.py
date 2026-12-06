from __future__ import annotations
from pathlib import Path
import json,numpy as np
from .io import read_json,write_json,sha256_file
from .surrogate import load_bundle
from .montecarlo import sample_features,streaming_ppim


def _save_mapset(out_dir:Path,prefix:str,obj):
    meta={}
    if isinstance(obj,dict):
        for k,v in obj.items():
            if isinstance(v,dict): meta[k]=_save_mapset(out_dir,f'{prefix}_{k}',v)
            elif isinstance(v,np.ndarray):
                p=out_dir/f'{prefix}_{k}.npy';np.save(p,v);meta[k]={"path":str(p),"sha256":sha256_file(p),"shape":list(v.shape)}
            else: meta[k]=v
        return meta
    if isinstance(obj,np.ndarray):
        p=out_dir/f'{prefix}.npy';np.save(p,obj);return {"path":str(p),"sha256":sha256_file(p),"shape":list(obj.shape)}
    return obj

def build_ppim(bundle_path:Path,validation_report_path:Path,priors_path:Path,thresholds:dict,n:int,out_dir:Path,batch_size=128):
    vr=read_json(validation_report_path)
    if not vr.get('pass'): raise RuntimeError('PPIM blocked: sealed validation did not pass')
    bundle=load_bundle(bundle_path); priors=read_json(priors_path); X=sample_features(priors,n,int(priors.get('seed',20261028)))
    maps,unc=streaming_ppim(bundle,X,thresholds,batch_size=batch_size);out_dir=Path(out_dir);out_dir.mkdir(parents=True,exist_ok=True)
    manifest={"status":"PPIM_COMPUTED_NOT_YET_PROTOCOL_FROZEN","n":n,"bundle_sha256":sha256_file(bundle_path),"validation_report_sha256":sha256_file(validation_report_path),"priors_sha256":sha256_file(priors_path),"thresholds":thresholds,"maps":_save_mapset(out_dir,'PPIM',maps),"uncertainty":_save_mapset(out_dir,'UNCERTAINTY',unc)}
    write_json(out_dir/'ppim_manifest.json',manifest);return manifest
