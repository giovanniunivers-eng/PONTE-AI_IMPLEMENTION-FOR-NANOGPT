from pathlib import Path
import json
from jsonschema import Draft202012Validator

def test_unlocked_review_templates_do_not_validate_as_locked():
    root=Path(__file__).resolve().parents[1]
    pairs=[('configs/stage_a_mapping.reviewed.template.json','schemas/stage_a_reviewed_mapping.schema.json'),('configs/neck_state_mapping.locked.template.json','schemas/neck_state_mapping.schema.json')]
    for objp,sp in pairs:
        obj=json.loads((root/objp).read_text());schema=json.loads((root/sp).read_text());assert list(Draft202012Validator(schema).iter_errors(obj))
