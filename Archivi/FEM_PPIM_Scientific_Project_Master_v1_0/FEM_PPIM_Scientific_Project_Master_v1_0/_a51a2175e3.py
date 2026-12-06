from __future__ import annotations
from pathlib import Path
import json
import numpy as np
from .surrogate import SurrogateBundle,NECKS
from .ppim import consensus_rank


def _sample_one(rng,spec,n):
    d=spec['dist']
    if d=='uniform': return rng.uniform(spec['low'],spec['high'],n)
    if d=='triangular': return rng.triangular(spec['left'],spec['mode'],spec['right'],n)
    if d=='categorical': return rng.choice(spec['values'],size=n,p=spec['probabilities'])
    raise ValueError(d)

def sample_features(prior: dict,n:int,seed:int) -> np.ndarray:
    rng=np.random.default_rng(seed); p=prior['primary'] if 'primary' in prior else prior
    mass=_sample_one(rng,p['mass_kg'],n);vel=_sample_one(rng,p['velocity_ms'],n);press=_sample_one(rng,p['pressure_atm'],n)
    th=_sample_one(rng,p['theta_vertical_deg'],n);ph=_sample_one(rng,p['phi_lateral_deg'],n);cy=_sample_one(rng,p['contact_y_mm'],n);cz=_sample_one(rng,p['contact_z_mm'],n);neck=_sample_one(rng,p['neck_state'],n)
    one=np.stack([(neck==x).astype(float) for x in NECKS],axis=1)
    return np.column_stack([mass,vel,press,th,ph,cy,cz,one])

def streaming_ppim(bundle: SurrogateBundle,X: np.ndarray,thresholds: dict[str,list[float]],batch_size=128):
    result={}; uncertainty={}
    for fname,fs in bundle.fields.items():
        shape=fs.field_shape; size=int(np.prod(shape)); counts={float(t):np.zeros(size,dtype=np.uint64) for t in thresholds[fname]}
        nseen=0; mean=np.zeros(size,float); M2=np.zeros(size,float); surrogate_var_sum=np.zeros(size,float)
        comp2=np.square(fs.pod.components_)
        for i in range(0,len(X),batch_size):
            xb=X[i:i+batch_size]; A,S=fs.predict_coeff(xb,return_std=True); F=fs.pod.inverse_transform(A) # b x features
            b=len(F); newn=nseen+b
            batchmean=F.mean(axis=0); batchM2=((F-batchmean)**2).sum(axis=0)
            if nseen==0: mean=batchmean; M2=batchM2
            else:
                delta=batchmean-mean; mean += delta*b/newn; M2 += batchM2 + delta*delta*nseen*b/newn
            # approximate reconstruction variance from independent coefficient GP variances
            surrogate_var_sum += (np.square(S) @ comp2).sum(axis=0)
            for t,c in counts.items(): c += np.sum(F>t,axis=0,dtype=np.uint64)
            nseen=newn
        result[fname]={str(t):(c/nseen).reshape(shape) for t,c in counts.items()}
        uncertainty[fname]={
          'input_std':np.sqrt(M2/max(nseen-1,1)).reshape(shape),
          'surrogate_std_rms':np.sqrt(surrogate_var_sum/max(nseen,1)).reshape(shape),
          'mean_field':mean.reshape(shape),
        }
    # Consensus uses highest preregistered threshold per family only as a neutral summary; all threshold maps are preserved.
    summary=[]
    for fname in ('MPS','MPSR','AFS'):
        if fname in result:
            t=list(result[fname].keys())[-1]; summary.append(result[fname][t])
    result['CONSENSUS']=consensus_rank(summary) if summary else None
    return result,uncertainty
