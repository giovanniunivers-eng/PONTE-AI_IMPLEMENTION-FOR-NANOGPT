from __future__ import annotations
import os, shutil

def inspect_env():
    checks={}
    for var in ['VIVAPLUS_ROOT','LSDYNA_BIN','BALL_MODEL_ROOT','FEBIO_BIN','BRAIN_MODEL_ROOT']:
        v=os.environ.get(var); checks[var]={'value':v,'present':bool(v)}
        if var.endswith('_BIN') and v: checks[var]['executable_found']=bool(shutil.which(v) or os.path.exists(v))
        elif v: checks[var]['path_exists']=os.path.exists(v)
    return checks
