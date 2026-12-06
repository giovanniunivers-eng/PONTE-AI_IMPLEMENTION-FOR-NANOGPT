from __future__ import annotations
import numpy as np

def synthetic_fields(n=200, shape=(24,24,24), seed=42):
    """Software test only. Not patient data and not a FEM solution."""
    rng=np.random.default_rng(seed)
    zz,yy,xx=np.indices(shape)
    c=np.array(shape)/2
    base=np.exp(-(((xx-c[2])/5)**2+((yy-c[1])/6)**2+((zz-c[0])/4)**2))
    fields=[]
    for _ in range(n):
        scale=rng.lognormal(mean=-2.0,sigma=.25)
        noise=rng.normal(0,.003,size=shape)
        fields.append(np.clip(scale*base+noise,0,None))
    return np.stack(fields)
