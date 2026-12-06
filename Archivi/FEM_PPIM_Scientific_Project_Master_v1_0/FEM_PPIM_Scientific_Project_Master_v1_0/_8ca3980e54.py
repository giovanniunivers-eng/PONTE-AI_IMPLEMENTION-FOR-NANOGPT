from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
from .validation import validate_run_inputs, unresolved_lock_fields
from .io import read_json, write_json
from .envcheck import inspect_env
from .mock import synthetic_fields
from .ppim import exceedance_probability, consensus_rank
from .assets import asset_plan
from .vivaplus import write_inspection
from .febio_motion import write_febio_motion_fragment
from .surrogate import fit_bundle,save_bundle,freeze_manifest
from .sealed_validation import predict_and_freeze_validation
from .validation_metrics import score_sealed_validation
from .ppim_build import build_ppim
from .execution import prepare_stage_a,execute_stage_a,prepare_stage_b,execute_stage_b
from .controller import (
    TRAINING_IDS, VALIDATION_IDS, select_runs, ensure_training_only,
    write_repository_manifest, write_case_plans, gate_states, gates_as_dict,
)

ROOT=Path(__file__).resolve().parents[2]

def main(argv=None):
    p=argparse.ArgumentParser(prog='femppim'); sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('validate')
    sub.add_parser('inspect-env')
    lk=sub.add_parser('check-lock'); lk.add_argument('--file',default='configs/model_lock.template.json')
    md=sub.add_parser('mock-demo'); md.add_argument('--out',default='demo_output')
    hr=sub.add_parser('hash-repo'); hr.add_argument('--out',default='manifests/repository_sha256.json')
    gs=sub.add_parser('gate-status'); gs.add_argument('--json-out',default=None)
    lr=sub.add_parser('list-runs'); lr.add_argument('--kind',choices=['training','validation','all'],default='training')
    pc=sub.add_parser('plan-cases'); pc.add_argument('--kind',choices=['training','validation','all'],default='training'); pc.add_argument('--out',default='dry_run_plans')
    sub.add_parser('asset-plan')
    iv=sub.add_parser('inspect-vivaplus'); iv.add_argument('root'); iv.add_argument('--out',default='manifests/vivaplus_inspection.json')
    fm=sub.add_parser('render-febio-motion'); fm.add_argument('kinematics_csv'); fm.add_argument('--rigid-body',required=True); fm.add_argument('--out',required=True)
    fs=sub.add_parser('fit-surrogate'); fs.add_argument('--out',default='models/surrogate_bundle.pkl'); fs.add_argument('--freeze',default='manifests/surrogate_freeze.json')
    pv=sub.add_parser('freeze-validation-predictions'); pv.add_argument('--bundle',default='models/surrogate_bundle.pkl'); pv.add_argument('--out',default='sealed_validation_predictions')
    sv=sub.add_parser('score-validation'); sv.add_argument('--prediction-freeze',default='sealed_validation_predictions/validation_prediction_freeze.json'); sv.add_argument('--out',default='manifests/validation_report.json')
    bp=sub.add_parser('build-ppim'); bp.add_argument('--bundle',default='models/surrogate_bundle.pkl'); bp.add_argument('--validation-report',default='manifests/validation_report.json'); bp.add_argument('--priors',default='configs/monte_carlo_priors.json'); bp.add_argument('--thresholds-json',required=True); bp.add_argument('--n',type=int,default=500000); bp.add_argument('--batch-size',type=int,default=128); bp.add_argument('--out',default='ppim_output')
    pa=sub.add_parser('prepare-stage-a'); pa.add_argument('--kind',choices=['training','validation'],default='training'); pa.add_argument('--lock',default=None)
    ea=sub.add_parser('execute-stage-a'); ea.add_argument('--kind',choices=['training','validation'],default='training'); ea.add_argument('--lock',default=None); ea.add_argument('--real',action='store_true')
    pb=sub.add_parser('prepare-stage-b'); pb.add_argument('--kind',choices=['training','validation'],default='training'); pb.add_argument('--lock',default=None)
    eb=sub.add_parser('execute-stage-b'); eb.add_argument('--kind',choices=['training','validation'],default='training'); eb.add_argument('--lock',default=None); eb.add_argument('--real',action='store_true')
    a=p.parse_args(argv)
    if a.cmd=='validate':
        errs=validate_run_inputs(ROOT)
        if errs: print('\n'.join(errs)); return 1
        print('PASS: 48/48 locked run inputs valid; validation seal intact.'); return 0
    if a.cmd=='inspect-env':
        print(json.dumps(inspect_env(),indent=2)); return 0
    if a.cmd=='check-lock':
        obj=read_json(ROOT/a.file); u=unresolved_lock_fields(obj)
        if u: print('UNRESOLVED:\n'+'\n'.join(u)); return 2
        print('LOCK COMPLETE'); return 0
    if a.cmd=='mock-demo':
        out=ROOT/a.out; out.mkdir(parents=True,exist_ok=True)
        f=synthetic_fields(); mps=exceedance_probability(f,0.10); mpsr=exceedance_probability(f*3.0,0.25); afs=exceedance_probability(f*.85,0.08); c=consensus_rank([mps,mpsr,afs])
        np.save(out/'SYNTHETIC_PPIM_MPS.npy',mps); np.save(out/'SYNTHETIC_PPIM_MPSR.npy',mpsr); np.save(out/'SYNTHETIC_PPIM_AFS.npy',afs); np.save(out/'SYNTHETIC_PPIM_CONSENSUS.npy',c)
        write_json(out/'SYNTHETIC_METADATA.json',{'synthetic':True,'not_patient_data':True,'not_fem_results':True,'purpose':'software test'})
        print('Wrote SYNTHETIC demo only:',out); return 0
    if a.cmd=='hash-repo':
        out=write_repository_manifest(ROOT, ROOT/a.out)
        print(out)
        return 0
    if a.cmd=='gate-status':
        states=gate_states(ROOT)
        for s in states:
            print(f'{s.gate:22s} {s.status:8s} {s.reason}')
        if a.json_out:
            write_json(ROOT/a.json_out, gates_as_dict(states))
        return 0
    if a.cmd=='list-runs':
        ids=select_runs(a.kind)
        if a.kind=='training': ensure_training_only(ids)
        print('\n'.join(ids)); return 0
    if a.cmd=='asset-plan':
        print(json.dumps(asset_plan(),indent=2)); return 0
    if a.cmd=='inspect-vivaplus':
        r=write_inspection(Path(a.root),ROOT/a.out); print(json.dumps(r,indent=2)); return 0
    if a.cmd=='render-febio-motion':
        print(write_febio_motion_fragment(Path(a.kinematics_csv),Path(a.out),a.rigid_body)); return 0
    if a.cmd=='fit-surrogate':
        th=read_json(ROOT/'config/thresholds.json'); b=fit_bundle(ROOT,variance_target=float(th['pod_variance_target'])); pth=save_bundle(b,ROOT/a.out); freeze_manifest(pth,b,ROOT/a.freeze); print(pth); return 0
    if a.cmd=='freeze-validation-predictions':
        m=predict_and_freeze_validation(ROOT,ROOT/a.bundle,ROOT/a.out); print(json.dumps({'status':m['status'],'out':str(ROOT/a.out)},indent=2)); return 0
    if a.cmd=='score-validation':
        r=score_sealed_validation(ROOT,ROOT/a.prediction_freeze,ROOT/a.out); print(json.dumps({'pass':r['pass'],'primary_median_p95_relative_error':r['primary_median_p95_relative_error']},indent=2)); return 0 if r['pass'] else 3
    if a.cmd=='build-ppim':
        thresholds=json.loads(a.thresholds_json); m=build_ppim(ROOT/a.bundle,ROOT/a.validation_report,ROOT/a.priors,thresholds,a.n,ROOT/a.out,a.batch_size); print(json.dumps({'status':m['status'],'out':str(ROOT/a.out)},indent=2)); return 0
    if a.cmd=='prepare-stage-a':
        print(json.dumps(prepare_stage_a(ROOT,a.kind,a.lock,True),indent=2)); return 0
    if a.cmd=='execute-stage-a':
        print(json.dumps(execute_stage_a(ROOT,a.kind,a.lock,not a.real),indent=2)); return 0
    if a.cmd=='prepare-stage-b':
        print(json.dumps(prepare_stage_b(ROOT,a.kind,a.lock,True),indent=2)); return 0
    if a.cmd=='execute-stage-b':
        print(json.dumps(execute_stage_b(ROOT,a.kind,a.lock,not a.real),indent=2)); return 0
    if a.cmd=='plan-cases':
        paths=write_case_plans(ROOT, ROOT/a.out, a.kind)
        print(f'Wrote {len(paths)} deterministic dry-run case plans to {ROOT/a.out}')
        if a.kind=='training':
            assert tuple(p.name[:3] for p in paths if p.name.startswith('V')) == ()
        return 0
    return 1

if __name__=='__main__': raise SystemExit(main())
