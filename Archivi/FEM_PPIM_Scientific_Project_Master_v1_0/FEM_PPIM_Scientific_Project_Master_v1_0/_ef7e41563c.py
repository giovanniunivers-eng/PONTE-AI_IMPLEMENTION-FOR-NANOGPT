from __future__ import annotations
import numpy as np

def p95(field): return float(np.nanpercentile(np.asarray(field,float),95))
def csdm(field, threshold):
    a=np.asarray(field,float); finite=np.isfinite(a)
    return float(np.mean(a[finite] > threshold)) if finite.any() else float('nan')
def hotspot_mask(field, top_fraction):
    if not (0 < top_fraction < 1): raise ValueError('top_fraction must be in (0,1)')
    a=np.asarray(field,float); finite=np.isfinite(a)
    if not finite.any(): return np.zeros_like(a,dtype=bool)
    thr=np.nanpercentile(a, 100*(1-top_fraction))
    return finite & (a >= thr)
def hotspot_centroid_xyz(mask, coords_xyz):
    m=np.asarray(mask,bool); c=np.asarray(coords_xyz,float)
    if c.shape != m.shape+(3,): raise ValueError('coords shape mismatch')
    pts=c[m]
    return [float(x) for x in pts.mean(axis=0)] if len(pts) else [float('nan')]*3

def compute_field_endpoints(field, voxel_volume_mm3=1.0, strain_thresholds=(0.10,0.15,0.20,0.25)):
    a=np.asarray(field,float)
    out={'p95':p95(a),'max':float(np.nanmax(a))}
    out['csdm']={str(t):csdm(a,t) for t in strain_thresholds}
    out['hotspot_volume_mm3']={str(frac): float(hotspot_mask(a,frac).sum()*voxel_volume_mm3) for frac in (0.01,0.05,0.10,0.20)}
    return out
