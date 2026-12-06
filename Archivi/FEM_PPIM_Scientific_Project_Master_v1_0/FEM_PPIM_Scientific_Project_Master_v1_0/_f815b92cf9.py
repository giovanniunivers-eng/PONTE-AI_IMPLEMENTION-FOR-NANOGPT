from pathlib import Path
import csv,math
from femppim.kinematics import quaternion_series_to_rotation_vectors
from femppim.febio_motion import febio_motion_fragment

def test_quaternion_rotation_vector_z90():
    q=[(1,0,0,0),(math.cos(math.pi/4),0,0,math.sin(math.pi/4))]
    r=quaternion_series_to_rotation_vectors(q); assert abs(r[1][2]-math.pi/2)<1e-9

def test_quaternion_sign_invariance():
    a=math.pi/6; q=(math.cos(a/2),math.sin(a/2),0,0); qn=tuple(-x for x in q)
    r=quaternion_series_to_rotation_vectors([(1,0,0,0),q,qn]); assert abs(r[1][0]-r[2][0])<1e-9

def _write_csv(path):
    cols=['time_ms','tx_mm','ty_mm','tz_mm','vx_mm_per_ms','vy_mm_per_ms','vz_mm_per_ms','ax_mm_per_ms2','ay_mm_per_ms2','az_mm_per_ms2','qw','qx','qy','qz','wx_rad_per_ms','wy_rad_per_ms','wz_rad_per_ms','alphax_rad_per_ms2','alphay_rad_per_ms2','alphaz_rad_per_ms2']
    rows=[
      [0,1,2,3,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,0],
      [1,2,4,6,1,2,3,0,0,0,math.cos(math.pi/8),0,0,math.sin(math.pi/8),0,0,0,0,0,0],
    ]
    with open(path,'w',newline='') as f:
        w=csv.writer(f);w.writerow(cols);w.writerows(rows)

def test_febio_fragment_contains_six_dof(tmp_path):
    p=tmp_path/'k.csv'; _write_csv(p); x=febio_motion_fragment(p,'skull_driver')
    assert x.count('type="rigid_displacement"')==3
    assert 'type="rigid_rotation_vector"' in x
    assert '<point>1,1</point>' in x # tx relative displacement
