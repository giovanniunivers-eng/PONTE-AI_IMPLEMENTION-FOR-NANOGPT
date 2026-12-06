from __future__ import annotations
from pathlib import Path
from abc import ABC, abstractmethod
import os, subprocess, shutil
from .febio_motion import write_febio_motion_fragment, merge_motion_into_febio
from .kinematics import validate_kinematics_csv
from .io import write_json

class StageBAdapter(ABC):
    @abstractmethod
    def prepare_case(self, run_dir: Path, kinematics_csv: Path, model_lock: dict, dry_run=True): ...
    @abstractmethod
    def execute(self, run_dir: Path, dry_run=True): ...
    @abstractmethod
    def extract(self, run_dir: Path): ...

class FEBioBrainAdapter(StageBAdapter):
    def _check_lock(self, model_lock):
        s=model_lock.get('stage_b',{}); unresolved=[]
        for k in ['solver_version','brain_model_id','mesh_hash','material_set_id','primary_fibre_orientation_source','skull_boundary_set','base_feb_path']:
            if 'TBD' in str(s.get(k,'')) or str(s.get(k,'')).startswith('LOCK_') or s.get(k) in ('',None): unresolved.append(k)
        if unresolved:
            print('[USER-MODE ADVISORY] Stage B lock unresolved fields: ' + ', '.join(unresolved))
        return s

    def prepare_case(self, run_dir, kinematics_csv, model_lock, dry_run=True):
        s=self._check_lock(model_lock); run_dir=Path(run_dir); kinematics_csv=Path(kinematics_csv)
        errs=validate_kinematics_csv(kinematics_csv)
        if errs: raise RuntimeError('invalid kinematics: '+'; '.join(errs))
        out=run_dir/'stage_b'/'native_input'; out.mkdir(parents=True,exist_ok=True)
        base=Path(s['base_feb_path'])
        if not base.exists(): raise RuntimeError(f'locked base_feb_path missing: {base}')
        shutil.copy2(base,out/'brain_base.locked.feb')
        frag=write_febio_motion_fragment(kinematics_csv,out/'skull_motion.fragment.xml',str(s['skull_boundary_set']))
        merged=merge_motion_into_febio(out/'brain_base.locked.feb',kinematics_csv,out/'brain_case.feb',str(s['skull_boundary_set']))
        write_json(run_dir/'derived'/'stage_b_prepare.json',{
            "status":"PREPARED","dry_run":bool(dry_run),"motion_fragment":str(frag),
            "base_feb":str(out/'brain_base.locked.feb'),"brain_case_feb":str(out/'brain_case.feb'),
            "motion_merge":merged,"integration_required":False
        })
        return out/'brain_case.feb'

    def execute(self, run_dir, dry_run=True):
        run_dir=Path(run_dir); final=run_dir/'stage_b'/'native_input'/'brain_case.feb'; exe=os.environ.get('FEBIO_BIN')
        if dry_run: return {"status":"DRY_RUN","command":[exe or '$FEBIO_BIN','-i',str(final),'-p',str(run_dir/'stage_b'/'native_output'/'brain_case.xplt'),'-o',str(run_dir/'stage_b'/'native_output'/'brain_case.log')]}
        if not final.exists(): raise RuntimeError('brain_case.feb missing; integrate locked base model with motion fragment first')
        if not exe or not Path(exe).exists(): raise RuntimeError('FEBIO_BIN missing/not executable')
        out=run_dir/'stage_b'/'native_output'; out.mkdir(parents=True,exist_ok=True)
        proc=subprocess.run([exe,'-i',str(final),'-p',str(out/'brain_case.xplt'),'-o',str(out/'brain_case.log')],cwd=out,capture_output=True,text=True)
        (run_dir/'logs'/'febio.stdout.log').write_text(proc.stdout,encoding='utf-8')
        (run_dir/'logs'/'febio.stderr.log').write_text(proc.stderr,encoding='utf-8')
        if proc.returncode: raise RuntimeError(f'FEBio failed: {proc.returncode}')
        return {"status":"DONE","returncode":proc.returncode}

    def extract(self, run_dir):
        marker=Path(run_dir)/'derived'/'fields'/'stage_b_complete.json'
        if not marker.exists(): raise RuntimeError('portable Stage-B fields not extracted; external xplt extractor required')
        return marker
