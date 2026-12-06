from __future__ import annotations
from pathlib import Path
import json, numpy as np
from .controller import VALIDATION_IDS, load_run_input
from .surrogate import load_bundle,feature_matrix
from .io import write_json,sha256_file


def predict_and_freeze_validation(root: Path,bundle_path: Path,out_dir: Path):
    root=Path(root);out_dir=Path(out_dir);out_dir.mkdir(parents=True,exist_ok=True);bundle=load_bundle(bundle_path);X=feature_matrix(root,VALIDATION_IDS)
    manifest={"status":"PREDICTIONS_FROZEN_BEFORE_VALIDATION_OUTPUT_UNBLINDING","bundle_sha256":sha256_file(bundle_path),"validation_run_ids":list(VALIDATION_IDS),"fields":{}}
    for name,fs in bundle.fields.items():
        A,S=fs.predict_coeff(X,return_std=True);F=fs.pod.inverse_transform(A).reshape((len(X),)+fs.field_shape)
        manifest['fields'][name]={}
        for rid,arr,std in zip(VALIDATION_IDS,F,S):
            p=out_dir/f'{rid}.{name}.pred.npy';np.save(p,arr);manifest['fields'][name][rid]={"path":str(p),"sha256":sha256_file(p),"coeff_std_mean":float(np.mean(std))}
    write_json(out_dir/'validation_prediction_freeze.json',manifest);return manifest
