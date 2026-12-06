from pathlib import Path
from femppim.kinematics import validate_kinematics_csv

def test_kinematics_contract(tmp_path):
    p=tmp_path/'k.csv'
    p.write_text('time_ms,tx_mm,ty_mm,tz_mm,vx_mm_per_ms,vy_mm_per_ms,vz_mm_per_ms,ax_mm_per_ms2,ay_mm_per_ms2,az_mm_per_ms2,qw,qx,qy,qz,wx_rad_per_ms,wy_rad_per_ms,wz_rad_per_ms,alphax_rad_per_ms2,alphay_rad_per_ms2,alphaz_rad_per_ms2\n0,0,0,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,0\n1,0,0,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,0\n')
    assert validate_kinematics_csv(p)==[]
