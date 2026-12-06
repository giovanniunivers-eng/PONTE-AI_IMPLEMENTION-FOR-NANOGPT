from __future__ import annotations
from pathlib import Path
from abc import ABC, abstractmethod
import os, subprocess, json
from .lsdyna_case import build_case_wrapper
from .io import write_json

class StageAAdapter(ABC):
    @abstractmethod
    def prepare_case(self, run_dir: Path, run_input: dict, model_lock: dict, dry_run=True): ...
    @abstractmethod
    def execute(self, run_dir: Path, dry_run=True): ...
    @abstractmethod
    def extract(self, run_dir: Path): ...

class LSDynaVivaPlusAdapter(StageAAdapter):
    """Stage-A wrapper. It can render deterministic case scaffolds once the model lock is complete.
    Real LS-DYNA parameter injection/contact/ball details remain delegated to the locked football adapter.
    """
    def prepare_case(self, run_dir, run_input, model_lock, dry_run=True):
        out=Path(run_dir)/'native_input'
        prov=build_case_wrapper(run_input,model_lock,out)
        write_json(Path(run_dir)/'derived'/'stage_a_prepare.json',{"status":"PREPARED","dry_run":bool(dry_run),"provenance":prov})
        return out/'main.key'

    def execute(self, run_dir, dry_run=True):
        run_dir=Path(run_dir); deck=run_dir/'native_input'/'main.key'
        exe=os.environ.get('LSDYNA_BIN')
        if dry_run:
            return {"status":"DRY_RUN","command":[exe or '$LSDYNA_BIN',f'i={deck}','ncpu=${LSDYNA_NCPU:-8}']}
        if not exe or not Path(exe).exists(): raise RuntimeError('LSDYNA_BIN missing/not executable')
        ncpu=os.environ.get('LSDYNA_NCPU','8')
        proc=subprocess.run([exe,f'i={deck}',f'ncpu={ncpu}'],cwd=run_dir/'native_output',capture_output=True,text=True)
        (run_dir/'logs'/'lsdyna.stdout.log').write_text(proc.stdout,encoding='utf-8')
        (run_dir/'logs'/'lsdyna.stderr.log').write_text(proc.stderr,encoding='utf-8')
        if proc.returncode: raise RuntimeError(f'LS-DYNA failed: {proc.returncode}')
        return {"status":"DONE","returncode":proc.returncode}

    def extract(self, run_dir):
        """Extraction intentionally validates normalized CSV produced by a locked Dynasaur/LS-DYNA extractor.
        Binary binout parsing is not reimplemented here because exact VIVA+ metadata and extraction library are external assets.
        """
        from .kinematics import validate_kinematics_csv
        p=Path(run_dir)/'derived'/'head_kinematics.csv'
        if not p.exists(): raise RuntimeError('head_kinematics.csv missing; run locked VIVA+/Dynasaur extractor first')
        e=validate_kinematics_csv(p)
        if e: raise RuntimeError('invalid Stage-A kinematics: '+'; '.join(e))
        return p
