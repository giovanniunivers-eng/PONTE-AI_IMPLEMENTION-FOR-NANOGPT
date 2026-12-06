#!/usr/bin/env python3
from pathlib import Path
import argparse, json, sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from femppim.assets import asset_plan,download_asset,safe_extract_zip,build_lock_record

p=argparse.ArgumentParser(); p.add_argument('asset',choices=['vivaplus-2.0.1']); p.add_argument('--allow-network',action='store_true'); p.add_argument('--extract',action='store_true'); p.add_argument('--dest',default=None)
a=p.parse_args()
dest=Path(a.dest) if a.dest else ROOT/'external_models'/'downloads'/'vivaplus-v2.0.1.zip'
info=download_asset(a.asset,dest,allow_network=a.allow_network); print(json.dumps(info,indent=2))
if a.allow_network and a.extract:
    out=ROOT/'external_models'/'vivaplus-v2.0.1'; files=safe_extract_zip(dest,out); print(f'extracted {len(files)} entries to {out}')
    lock=build_lock_record(a.asset,dest,out); (ROOT/'manifests'/'vivaplus_asset_lock.candidate.json').write_text(json.dumps(lock,indent=2)+'\n')
