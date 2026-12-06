#!/usr/bin/env python3
from pathlib import Path
import argparse,json,sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from femppim.locking import finalize_model_lock
from femppim.io import read_json,write_json,sha256_file
p=argparse.ArgumentParser(); p.add_argument('--candidate',default=str(ROOT/'configs/model_lock.candidate.json')); p.add_argument('--reviewed-by',required=True); p.add_argument('--review-note',required=True); p.add_argument('--out',default=str(ROOT/'configs/model_lock.locked.json')); a=p.parse_args()
o=finalize_model_lock(read_json(Path(a.candidate)),reviewed_by=a.reviewed_by,review_note=a.review_note); write_json(Path(a.out),o); print(json.dumps({'out':a.out,'sha256':sha256_file(Path(a.out))},indent=2))
