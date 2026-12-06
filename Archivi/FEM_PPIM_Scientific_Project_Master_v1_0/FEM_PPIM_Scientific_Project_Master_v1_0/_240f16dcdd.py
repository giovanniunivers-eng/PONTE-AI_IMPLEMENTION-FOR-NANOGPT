from __future__ import annotations
from pathlib import Path
import json, os, subprocess, copy
from jsonschema import Draft202012Validator
from .io import read_json, write_json, sha256_file
from .vivaplus import inspect_vivaplus
from .validation import unresolved_lock_fields


def _validate_schema(obj: dict, schema_path: Path) -> list[str]:
    schema=read_json(schema_path); v=Draft202012Validator(schema)
    return [e.message for e in v.iter_errors(obj)]


def _resolve_local_path(root: Path, value: str) -> Path:
    p=Path(value); return p if p.is_absolute() else root/p


def _hash_tree(root: Path) -> str:
    import hashlib
    h=hashlib.sha256(); root=Path(root)
    for p in sorted(root.rglob('*')):
        if not p.is_file(): continue
        rel=p.relative_to(root).as_posix().encode(); h.update(rel); h.update(bytes.fromhex(sha256_file(p)))
    return h.hexdigest()


def febio_version(exe: Path) -> str:
    try:
        proc=subprocess.run([str(exe),'-info','-norun'],capture_output=True,text=True,timeout=20)
        txt=(proc.stdout+'\n'+proc.stderr).strip()
        return txt[:4000] if txt else f'RETURNCODE={proc.returncode}'
    except Exception as e:
        return f'UNAVAILABLE:{type(e).__name__}:{e}'


def create_model_lock_candidate(package_root: Path) -> dict:
    package_root=Path(package_root)
    template=read_json(package_root/'configs/model_lock.template.json')
    out=copy.deepcopy(template); out['status']='CANDIDATE_FOR_REVIEW'; blockers=[]; evidence={}

    # VIVA+
    vr=os.environ.get('VIVAPLUS_ROOT')
    if vr and Path(vr).exists():
        ir=inspect_vivaplus(Path(vr)); evidence['vivaplus_inspection']=ir
        if ir.get('main_key'):
            out['stage_a']['vivaplus_release']='2.0.1_LOCAL_CANDIDATE_REVIEW_REQUIRED'
            out['stage_a']['main_key_path']=str(Path(vr)/ir['main_key'])
            out['stage_a']['mesh_hash']=_hash_tree(Path(vr))
            # Recommend exact output settings only if present; control card setup remains human-reviewed.
            outputs=ir.get('named_files',{})
            cc=(outputs.get('vivaplus-91-output-settings.k') or [None])[0]
            if cc: out['stage_a']['recommended_control_cards_path']=str(Path(vr)/cc)
            out['stage_a']['head_cg_output_mapping']={
                'status':'CANDIDATE_REVIEW_REQUIRED', 'expected_label':'HE-Head-CoG-Local',
                'inspection_hits':ir.get('text_hits',{}).get('HE-Head-CoG-Local',[]),
                'source_root':str(Path(vr))
            }
        else: blockers.append('VIVA+ main 50M-standing key not found')
    else: blockers.append('VIVAPLUS_ROOT missing')

    # LS-DYNA external executable: hash only; build string must be operator-confirmed.
    ld=os.environ.get('LSDYNA_BIN')
    if ld and Path(ld).exists():
        out['stage_a']['solver_build']=f'EXE_SHA256:{sha256_file(Path(ld))}:REVIEW_BUILD_STRING'
        evidence['lsdyna_executable']={'path':ld,'sha256':sha256_file(Path(ld))}
    else: blockers.append('LSDYNA_BIN missing')

    # Ball contract
    br=os.environ.get('BALL_MODEL_ROOT')
    if br and Path(br).exists():
        brp=Path(br); cp=brp/'ball_model_contract.json'
        if cp.exists():
            c=read_json(cp); errs=_validate_schema(c,package_root/'schemas/ball_model_contract.schema.json')
            if errs: blockers.append('ball_model_contract invalid: '+'; '.join(errs))
            else:
                main=_resolve_local_path(brp,c['main_include_path']); val=_resolve_local_path(brp,c['validation_report_path'])
                if not main.exists(): blockers.append(f'ball main include missing: {main}')
                elif sha256_file(main).lower()!=c['model_sha256'].lower(): blockers.append('ball main include SHA256 mismatch')
                elif not val.exists(): blockers.append(f'ball validation report missing: {val}')
                else:
                    out['stage_a']['ball_model_id']=c['model_id']; out['stage_a']['ball_model_hash']=c['model_sha256'];
                    out['stage_a']['ball_contract']={**c,'main_include_path':str(main),'validation_report_path':str(val)}
        else: blockers.append('BALL_MODEL_ROOT/ball_model_contract.json missing')
    else: blockers.append('BALL_MODEL_ROOT missing')

    # FEBio executable
    fe=os.environ.get('FEBIO_BIN')
    if fe and Path(fe).exists():
        out['stage_b']['solver_version']=febio_version(Path(fe))
        evidence['febio_executable']={'path':fe,'sha256':sha256_file(Path(fe)),'info':out['stage_b']['solver_version']}
    else: blockers.append('FEBIO_BIN missing')

    # Brain model contract
    bm=os.environ.get('BRAIN_MODEL_ROOT')
    if bm and Path(bm).exists():
        bmp=Path(bm); cp=bmp/'brain_model_contract.json'
        if cp.exists():
            c=read_json(cp); errs=_validate_schema(c,package_root/'schemas/brain_model_contract.schema.json')
            if errs: blockers.append('brain_model_contract invalid: '+'; '.join(errs))
            else:
                base=_resolve_local_path(bmp,c['base_feb_path'])
                if not base.exists(): blockers.append(f'brain base FEB missing: {base}')
                elif sha256_file(base).lower()!=c['mesh_sha256'].lower(): blockers.append('brain base FEB SHA256 mismatch')
                else:
                    out['stage_b'].update({
                      'brain_model_id':c['brain_model_id'],'base_feb_path':str(base),'mesh_hash':c['mesh_sha256'],
                      'material_set_id':c['material_set_id'],'primary_fibre_orientation_source':c['primary_fibre_orientation_source'],
                      'skull_boundary_set':c['skull_boundary_set'],'unit_system':c['unit_system']})
        else: blockers.append('BRAIN_MODEL_ROOT/brain_model_contract.json missing')
    else: blockers.append('BRAIN_MODEL_ROOT missing')

    # Human-reviewed Stage-A anatomical/output mappings.
    map_path=package_root/'configs/stage_a_mapping.reviewed.json'
    if map_path.exists():
        m=read_json(map_path); errs=_validate_schema(m,package_root/'schemas/stage_a_reviewed_mapping.schema.json')
        if errs: blockers.append('stage_a_mapping.reviewed.json invalid: '+'; '.join(errs))
        else:
            out['stage_a']['head_cg_output_mapping']=m['head_cg_output_mapping']
            out['stage_a']['facial_contact_surface_mapping']=m['facial_contact_surface_mapping']
            if m.get('recommended_control_cards_path'): out['stage_a']['recommended_control_cards_path']=m['recommended_control_cards_path']
            evidence['stage_a_reviewed_mapping']={'path':str(map_path),'sha256':sha256_file(map_path),'reviewed_by':m['reviewed_by']}
    else: blockers.append('configs/stage_a_mapping.reviewed.json missing')

    # Human-reviewed neck-state implementation contract.
    neck_path=package_root/'configs/neck_state_mapping.locked.json'
    if neck_path.exists():
        n=read_json(neck_path); errs=_validate_schema(n,package_root/'schemas/neck_state_mapping.schema.json')
        if errs: blockers.append('neck_state_mapping.locked.json invalid: '+'; '.join(errs))
        else:
            # Verify implementation files and hashes; relative paths are resolved from package root.
            for state,rec in n['states'].items():
                fp=_resolve_local_path(package_root,rec['implementation_file'])
                if not fp.exists(): blockers.append(f'neck {state} implementation missing: {fp}')
                elif sha256_file(fp).lower()!=rec['sha256'].lower(): blockers.append(f'neck {state} implementation SHA256 mismatch')
            out['stage_a']['neck_state_mapping_file']=str(neck_path)
            evidence['neck_state_mapping']={'path':str(neck_path),'sha256':sha256_file(neck_path),'reviewed_by':n['reviewed_by']}
    else: blockers.append('configs/neck_state_mapping.locked.json missing')

    out['candidate_blockers']=blockers; out['evidence']=evidence
    out['candidate_complete_for_review']=not blockers and not unresolved_lock_fields(out)
    return out


def finalize_model_lock(candidate: dict, *, reviewed_by: str, review_note: str) -> dict:
    obj=copy.deepcopy(candidate)
    if obj.get('candidate_blockers'): raise RuntimeError('candidate still has blockers')
    unresolved=unresolved_lock_fields(obj)
    if unresolved: raise RuntimeError('unresolved lock fields: '+', '.join(unresolved))
    obj['status']='LOCKED'; obj['reviewed_by']=reviewed_by; obj['review_note']=review_note
    obj.pop('candidate_blockers',None); obj.pop('candidate_complete_for_review',None)
    return obj
