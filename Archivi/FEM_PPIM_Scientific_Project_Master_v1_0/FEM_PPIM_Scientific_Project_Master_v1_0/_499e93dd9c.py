from __future__ import annotations
import csv, math
from pathlib import Path

REQUIRED=['time_ms','tx_mm','ty_mm','tz_mm','vx_mm_per_ms','vy_mm_per_ms','vz_mm_per_ms',
'ax_mm_per_ms2','ay_mm_per_ms2','az_mm_per_ms2','qw','qx','qy','qz',
'wx_rad_per_ms','wy_rad_per_ms','wz_rad_per_ms','alphax_rad_per_ms2','alphay_rad_per_ms2','alphaz_rad_per_ms2']

def validate_kinematics_csv(path: Path, quaternion_tol=1e-3):
    errors=[]
    with open(path,newline='') as f:
        r=csv.DictReader(f)
        if r.fieldnames is None: return ['missing header']
        miss=[x for x in REQUIRED if x not in r.fieldnames]
        if miss: return ['missing columns: '+','.join(miss)]
        prev=None; n=0
        for row in r:
            n+=1; t=float(row['time_ms'])
            if prev is not None and t<=prev: errors.append(f'non-increasing time at row {n}')
            prev=t
            q=[float(row[k]) for k in ['qw','qx','qy','qz']]
            norm=math.sqrt(sum(x*x for x in q))
            if abs(norm-1)>quaternion_tol: errors.append(f'quaternion norm {norm} at row {n}')
        if n<2: errors.append('too few time samples')
    return errors



def load_kinematics_rows(path: Path):
    errors=validate_kinematics_csv(path)
    if errors: raise ValueError('; '.join(errors))
    with open(path,newline='') as f:
        return [dict(row) for row in csv.DictReader(f)]


def _qnormalize(q):
    n=math.sqrt(sum(x*x for x in q))
    if n == 0: raise ValueError('zero quaternion')
    return tuple(x/n for x in q)


def qconj(q):
    w,x,y,z=_qnormalize(q); return (w,-x,-y,-z)


def qmul(a,b):
    aw,ax,ay,az=a; bw,bx,by,bz=b
    return (
        aw*bw-ax*bx-ay*by-az*bz,
        aw*bx+ax*bw+ay*bz-az*by,
        aw*by-ax*bz+ay*bw+az*bx,
        aw*bz+ax*by-ay*bx+az*bw,
    )


def qrelative(q0,q):
    return _qnormalize(qmul(qconj(q0),_qnormalize(q)))


def quaternion_series_to_rotation_vectors(quaternions):
    """Convert quaternion series (w,x,y,z) to sign-continuous relative rotation vectors in radians.
    Each vector direction is axis, magnitude is angle. Reference is the first sample.
    """
    qs=[_qnormalize(tuple(map(float,q))) for q in quaternions]
    if not qs: return []
    # Make representation sign-continuous before computing relative rotations.
    cont=[qs[0]]
    for q in qs[1:]:
        prev=cont[-1]
        if sum(a*b for a,b in zip(prev,q)) < 0: q=tuple(-x for x in q)
        cont.append(q)
    q0=cont[0]; out=[]
    for q in cont:
        r=qrelative(q0,q)
        w=max(-1.0,min(1.0,r[0])); vx,vy,vz=r[1:]
        s=math.sqrt(vx*vx+vy*vy+vz*vz)
        if s < 1e-12:
            out.append((0.0,0.0,0.0)); continue
        angle=2.0*math.atan2(s,w)
        # Map to principal rotation to reduce wrap jumps.
        if angle > math.pi:
            angle -= 2*math.pi
        out.append((angle*vx/s, angle*vy/s, angle*vz/s))
    return out


def displacement_and_rotation_series(path: Path):
    rows=load_kinematics_rows(path)
    t=[float(r['time_ms']) for r in rows]
    x0=[float(rows[0][k]) for k in ('tx_mm','ty_mm','tz_mm')]
    disp=[tuple(float(r[k])-x0[i] for i,k in enumerate(('tx_mm','ty_mm','tz_mm'))) for r in rows]
    qs=[tuple(float(r[k]) for k in ('qw','qx','qy','qz')) for r in rows]
    rot=quaternion_series_to_rotation_vectors(qs)
    return t,disp,rot
