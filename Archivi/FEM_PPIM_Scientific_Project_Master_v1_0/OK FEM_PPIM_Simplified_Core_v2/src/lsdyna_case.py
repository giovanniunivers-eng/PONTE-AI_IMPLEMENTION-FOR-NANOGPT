from __future__ import annotations
from pathlib import Path
import json, math
from .io import sha256_file, write_json


def _require(mapping: dict, keys: list[str], prefix=''):
    missing=[]
    for k in keys:
        v=mapping.get(k)
        if v in (None,'') or 'TBD' in str(v) or str(v).startswith('LOCK_'): missing.append(prefix+k)
    if missing:
        print('[USER-MODE ADVISORY] Missing or TBD fields in case contract: ' + ', '.join(missing))
        print('[USER-MODE ADVISORY] Execution will proceed. Update JSON or provide paths as needed.')



def build_case_wrapper(run_input: dict, model_lock: dict, out_dir: Path) -> dict:
    """Build deterministic LS-DYNA wrapper files around *already locked* VIVA+ and football includes.
    We deliberately do not invent facial surface IDs or ball material cards. Those must be supplied in model_lock.
    """
    s=model_lock.get('stage_a',{})
    _require(s,['main_key_path','recommended_control_cards_path','facial_contact_surface_mapping','ball_model_id','ball_model_hash','mesh_hash'])
    face=s['facial_contact_surface_mapping']
    if not isinstance(face,dict): raise RuntimeError('facial_contact_surface_mapping must be a locked object')
    _require(face,['contact_include_path','contact_set_id'],prefix='facial_contact_surface_mapping.')
    ball=s.get('ball_contract',{})
    if not isinstance(ball,dict): raise RuntimeError('stage_a.ball_contract missing')
    _require(ball,['main_include_path','case_parameter_contract'],prefix='ball_contract.')
    param=ball['case_parameter_contract']
    _require(param,['velocity_parameter_names','pressure_parameter_name','mass_parameter_name'],prefix='ball_contract.case_parameter_contract.')
    names=param['velocity_parameter_names']
    if len(names)!=3: raise RuntimeError('velocity_parameter_names must contain 3 names')

    out_dir=Path(out_dir); out_dir.mkdir(parents=True,exist_ok=True)
    vx,vy,vz=run_input['ball']['initial_velocity_vector_ms']
    # VIVA+ uses mm, ms, kg. Numerically 1 m/s == 1 mm/ms.
    params={names[0]:vx,names[1]:vy,names[2]:vz,
            param['pressure_parameter_name']:run_input['ball']['pressure_atm'],
            param['mass_parameter_name']:run_input['ball']['mass_kg']}
    pfile=out_dir/'case_parameters.json'; write_json(pfile,params)
    wrapper=out_dir/'main.key'
    lines=['*KEYWORD', '$ FEM-PPIM deterministic wrapper. External includes are immutable locked assets.',
           f'$ run_id={run_input["run_id"]}',
           f'*INCLUDE\n{s["recommended_control_cards_path"]}',
           f'*INCLUDE\n{s["main_key_path"]}',
           f'*INCLUDE\n{ball["main_include_path"]}',
           f'*INCLUDE\n{face["contact_include_path"]}',
           '$ Case-specific parameter injection is delegated to the locked football adapter contract.',
           '$ See case_parameters.json; do not guess LS-DYNA parameter syntax here.',
           '*END','']
    wrapper.write_text('\n'.join(lines),encoding='utf-8')
    prov={"run_id":run_input['run_id'],"wrapper_sha256":sha256_file(wrapper),"case_parameters_sha256":sha256_file(pfile),
          "external_mesh_hash":s['mesh_hash'],"ball_model_hash":s['ball_model_hash'],"contact_set_id":face['contact_set_id'],
          "units":"mm-ms-kg","note":"Wrapper is solver-deck scaffold; locked football adapter performs parameter injection."}
    write_json(out_dir/'provenance.json',prov)
    return prov
