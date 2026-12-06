#!/usr/bin/env python3
from pathlib import Path
import argparse,sys,json
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from femppim.vivaplus import write_inspection
p=argparse.ArgumentParser(); p.add_argument('root'); p.add_argument('--out',default=str(ROOT/'manifests'/'vivaplus_inspection.json')); a=p.parse_args()
r=write_inspection(Path(a.root),Path(a.out)); print(json.dumps(r,indent=2))
