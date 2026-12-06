#!/usr/bin/env python3
from pathlib import Path
import argparse, json,sys
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/'src'))
from femppim.locking import create_model_lock_candidate
p=argparse.ArgumentParser(); p.add_argument('--out',default=str(ROOT/'configs/model_lock.candidate.json')); a=p.parse_args()
o=create_model_lock_candidate(ROOT); Path(a.out).write_text(json.dumps(o,indent=2)+'\n',encoding='utf-8'); print(json.dumps({'out':a.out,'blockers':o['candidate_blockers'],'complete_for_review':o['candidate_complete_for_review']},indent=2)); raise SystemExit(0 if o['candidate_complete_for_review'] else 2)
