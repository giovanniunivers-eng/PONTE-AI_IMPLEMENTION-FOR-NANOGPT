import json, shutil
from pathlib import Path
import numpy as np
from femppim.controller import TRAINING_IDS,VALIDATION_IDS
from femppim.surrogate import fit_bundle,feature_matrix
from femppim.montecarlo import sample_features,streaming_ppim

def _mini_root(tmp_path):
    src=Path(__file__).resolve().parents[1]
    (tmp_path/'runs').mkdir();
    for rid in TRAINING_IDS+VALIDATION_IDS:
        d=tmp_path/'runs'/rid/'derived'/'fields';d.mkdir(parents=True)
        shutil.copy2(src/'runs'/rid/'input.json',tmp_path/'runs'/rid/'input.json')
        run=json.loads((src/'runs'/rid/'input.json').read_text());v=run['ball']['velocity_ms'];y=run['impact_geometry']['contact_y_mm']
        base=np.arange(8,dtype=float).reshape(2,2,2)/100
        np.save(d/'MPS.npy',base+v/500+y/10000)
        np.save(d/'MPSR.npy',base*3+v/200)
        np.save(d/'AFS.npy',base*.8+v/700)
    return tmp_path

def test_surrogate_and_streaming_ppim(tmp_path):
    r=_mini_root(tmp_path);b=fit_bundle(r,variance_target=.95,seed=1)
    prior=json.loads((Path(__file__).resolve().parents[1]/'configs/monte_carlo_priors.json').read_text());X=sample_features(prior,50,1)
    res,u=streaming_ppim(b,X,{'MPS':[.05,.10],'MPSR':[.10,.20],'AFS':[.04,.08]},batch_size=10)
    assert res['MPS']['0.1'].shape==(2,2,2); assert np.all((res['MPS']['0.1']>=0)&(res['MPS']['0.1']<=1)); assert u['AFS']['input_std'].shape==(2,2,2); assert res['CONSENSUS'].shape==(2,2,2)
