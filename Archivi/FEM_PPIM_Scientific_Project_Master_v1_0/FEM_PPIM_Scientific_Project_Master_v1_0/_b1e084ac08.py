import csv,math
from pathlib import Path
from xml.etree import ElementTree as ET
from femppim.febio_motion import merge_motion_into_febio

def _kin(path):
    cols=['time_ms','tx_mm','ty_mm','tz_mm','vx_mm_per_ms','vy_mm_per_ms','vz_mm_per_ms','ax_mm_per_ms2','ay_mm_per_ms2','az_mm_per_ms2','qw','qx','qy','qz','wx_rad_per_ms','wy_rad_per_ms','wz_rad_per_ms','alphax_rad_per_ms2','alphay_rad_per_ms2','alphaz_rad_per_ms2']
    rows=[[0,0,0,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,0],[1,1,0,0,1,0,0,0,0,0,math.cos(math.pi/8),0,0,math.sin(math.pi/8),0,0,0,0,0,0]]
    with open(path,'w',newline='') as f: w=csv.writer(f); w.writerow(cols); w.writerows(rows)

def test_merge_allocates_ids_and_preserves_existing(tmp_path):
    base=tmp_path/'base.feb'; base.write_text('<?xml version="1.0"?><febio_spec version="4.0"><Material/><LoadData><load_controller id="8" type="loadcurve"><points><point>0,0</point></points></load_controller></LoadData><Boundary/></febio_spec>')
    k=tmp_path/'k.csv'; _kin(k); out=tmp_path/'out.feb'; info=merge_motion_into_febio(base,k,out,'skull')
    assert info['controller_id_start']==9
    r=ET.parse(out).getroot(); ids=[int(x.attrib['id']) for x in r.findall('./LoadData/load_controller')]
    assert ids==[8,9,10,11,12,13,14]
    assert len(r.findall('./Boundary/rigid_bc'))==4
