from __future__ import annotations
from dataclasses import dataclass,asdict
from enum import Enum
import numpy as np

class InterfaceState(str,Enum):
    P='PREDICTION'
    D='DIAGNOSTIC_IMAGING'
    C='CONCORDANCE'
    H='HOLDOUT_UNBLINDED'
    F='FUNCTION_INTEGRATED'

_ALLOWED={InterfaceState.P:{InterfaceState.D},InterfaceState.D:{InterfaceState.C},InterfaceState.C:{InterfaceState.H},InterfaceState.H:{InterfaceState.F},InterfaceState.F:set()}

@dataclass
class InterfaceSession:
    state: InterfaceState=InterfaceState.P
    holdout_unblinded: bool=False
    function_unblinded: bool=False
    def transition(self,target:InterfaceState):
        target=InterfaceState(target)
        if target not in _ALLOWED[self.state]: raise RuntimeError(f'illegal interface transition {self.state}->{target}')
        self.state=target
        if target in (InterfaceState.H,InterfaceState.F): self.holdout_unblinded=True
        if target is InterfaceState.F: self.function_unblinded=True
    def capabilities(self):
        return {
          'view_ppim':self.state in (InterfaceState.P,InterfaceState.C,InterfaceState.H,InterfaceState.F),
          'view_dmri':self.state in (InterfaceState.D,InterfaceState.C,InterfaceState.H,InterfaceState.F),
          'view_concordance':self.state in (InterfaceState.C,InterfaceState.H,InterfaceState.F),
          'view_holdout':self.holdout_unblinded,
          'view_function':self.function_unblinded,
        }

def harmonic_concordance(prediction,deviation,uncertainty=None,quality=None):
    b=np.asarray(prediction,float);d=np.asarray(deviation,float)
    if b.shape!=d.shape: raise ValueError('shape mismatch')
    eps=1e-15;c=2*b*d/(b+d+eps)
    if uncertainty is not None:
        u=np.asarray(uncertainty,float);c=c*np.clip(1-u,0,1)
    if quality is not None:
        q=np.asarray(quality,bool);c=np.where(q,c,np.nan)
    return c

def conjunction_mask(prediction,deviation,quality=None,pred_threshold=.90,dev_threshold=.95):
    b=np.asarray(prediction,float);d=np.asarray(deviation,float);m=(b>=pred_threshold)&(d>=dev_threshold)
    if quality is not None:m &= np.asarray(quality,bool)
    return m

def dice(a,b):
    a=np.asarray(a,bool);b=np.asarray(b,bool);den=a.sum()+b.sum();return float(2*(a&b).sum()/den) if den else 1.0

def jaccard(a,b):
    a=np.asarray(a,bool);b=np.asarray(b,bool);u=(a|b).sum();return float((a&b).sum()/u) if u else 1.0

def tract_fingerprint(rows):
    """Rows must already be ordered by biomechanical burden for confirmatory display."""
    out=[]
    for r in rows:
        x=dict(r)
        vals=[x.get('biomechanical_percentile'),x.get('dmri_percentile'),x.get('functional_percentile')]
        finite=[float(v) for v in vals if v is not None and np.isfinite(float(v))]
        x['network_concordance_median']=float(np.median(finite)) if finite else None
        out.append(x)
    return out
