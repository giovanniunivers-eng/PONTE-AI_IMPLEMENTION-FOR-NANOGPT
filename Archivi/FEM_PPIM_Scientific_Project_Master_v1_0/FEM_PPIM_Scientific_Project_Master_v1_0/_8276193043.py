from __future__ import annotations
import numpy as np

def exceedance_probability(fields, threshold):
    a=np.asarray(fields,float)
    if a.ndim < 2: raise ValueError('fields must be samples x ...')
    return np.nanmean(a > threshold, axis=0)

def percentile_rank_map(a):
    x=np.asarray(a,float); flat=x.ravel(); finite=np.isfinite(flat)
    out=np.full(flat.shape,np.nan,float)
    vals=flat[finite]; order=np.argsort(vals,kind='mergesort'); ranks=np.empty(len(vals),float); ranks[order]=(np.arange(len(vals))+0.5)/len(vals)
    out[finite]=ranks
    return out.reshape(x.shape)
def consensus_rank(maps):
    rs=np.stack([percentile_rank_map(m) for m in maps],axis=0)
    return np.nanmedian(rs,axis=0)
