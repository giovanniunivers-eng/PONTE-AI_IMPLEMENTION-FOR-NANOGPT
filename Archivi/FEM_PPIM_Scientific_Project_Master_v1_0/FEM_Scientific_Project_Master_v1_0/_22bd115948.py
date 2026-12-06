from pathlib import Path
from femppim.locking import create_model_lock_candidate, finalize_model_lock

def test_candidate_reports_blockers_without_env(monkeypatch):
    for x in ['VIVAPLUS_ROOT','LSDYNA_BIN','BALL_MODEL_ROOT','FEBIO_BIN','BRAIN_MODEL_ROOT']: monkeypatch.delenv(x,raising=False)
    root=Path(__file__).resolve().parents[1]; c=create_model_lock_candidate(root)
    assert not c['candidate_complete_for_review']; assert any('VIVAPLUS_ROOT' in x for x in c['candidate_blockers'])

def test_finalize_refuses_blocked():
    try: finalize_model_lock({'candidate_blockers':['x']},reviewed_by='r',review_note='n')
    except RuntimeError: pass
    else: raise AssertionError('expected blocker')
