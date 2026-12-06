#!/usr/bin/env python3
from pathlib import Path
import argparse,sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from femppim.febio_motion import write_febio_motion_fragment
p=argparse.ArgumentParser(); p.add_argument('kinematics_csv'); p.add_argument('--rigid-body',required=True); p.add_argument('--out',required=True); a=p.parse_args()
print(write_febio_motion_fragment(Path(a.kinematics_csv),Path(a.out),a.rigid_body))
