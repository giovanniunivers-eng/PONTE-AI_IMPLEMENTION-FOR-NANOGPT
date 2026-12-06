from pathlib import Path
import json
import pytest

from femppim.controller import (
    ALL_RUN_IDS, TRAINING_IDS, VALIDATION_IDS,
    ensure_training_only, deterministic_case_plan, repository_manifest,
)

ROOT = Path(__file__).resolve().parents[1]


def test_expected_run_counts():
    assert len(TRAINING_IDS) == 42
    assert len(VALIDATION_IDS) == 6
    assert len(ALL_RUN_IDS) == 48
    assert set(TRAINING_IDS).isdisjoint(VALIDATION_IDS)


def test_validation_seal_rejects_leakage():
    with pytest.raises(RuntimeError):
        ensure_training_only(["C01", "V01"])


def test_dry_run_case_plan_is_deterministic_and_blocked():
    a = deterministic_case_plan(ROOT, "C01")
    b = deterministic_case_plan(ROOT, "C01")
    assert a == b
    assert a["model_lock_resolved"] is False
    assert a["stage_a"]["real_execution_allowed"] is False
    assert a["stage_b"]["real_execution_allowed"] is False


def test_validation_case_plan_remains_sealed():
    p = deterministic_case_plan(ROOT, "V01")
    assert p["run_class"] == "SEALED_VALIDATION"


def test_repository_manifest_has_unique_paths():
    m = repository_manifest(ROOT)
    paths = [x["path"] for x in m["files"]]
    assert len(paths) == len(set(paths))
    assert "manifests/repository_sha256.json" not in paths


def test_gate_g5_not_pass_for_templates():
    from femppim.controller import gate_states
    states = {g.gate: g for g in gate_states(ROOT)}
    assert states["G5_QC"].status == "PENDING"
