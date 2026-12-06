from pathlib import Path
import json
from femppim.assets import asset_plan,download_asset
from femppim.vivaplus import inspect_vivaplus

def test_asset_plan_has_official_vivaplus():
    p=asset_plan(); assert p['vivaplus-2.0.1']['version']=='2.0.1'; assert 'zenodo.org' in p['vivaplus-2.0.1']['url']

def test_download_is_dry_run_by_default(tmp_path):
    x=download_asset('vivaplus-2.0.1',tmp_path/'x.zip'); assert x['status']=='DRY_RUN'; assert not (tmp_path/'x.zip').exists()

def test_vivaplus_inspector_on_minimal_layout(tmp_path):
    (tmp_path/'model/50M-standing').mkdir(parents=True); (tmp_path/'model/common').mkdir(parents=True); (tmp_path/'model/postprocess/Dynasaur').mkdir(parents=True)
    (tmp_path/'model/50M-standing/vivaplus-50M-standing.key').write_text('*KEYWORD\n*INCLUDE\nfoo.k\n*END\n')
    (tmp_path/'model/common/vivaplus-90-outputs-nodes.k').write_text('$ HE-Head-CoG-Local\n')
    (tmp_path/'model/postprocess/Dynasaur/00_vivaplus_IDs.def').write_text('HE-Head-CoG-Local\n')
    r=inspect_vivaplus(tmp_path); assert r['main_key']; assert r['ready_for_mapping']; assert r['text_hits'][r'HE-Head-CoG-Local']
