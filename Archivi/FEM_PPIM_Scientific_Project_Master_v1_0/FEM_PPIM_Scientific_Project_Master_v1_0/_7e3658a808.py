from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable
import json

from .io import read_json, sha256_file, write_json
from .validation import unresolved_lock_fields

CORE_IDS = tuple(f"C{i:02d}" for i in range(1, 37))
ANCHOR_IDS = tuple(f"A{i:02d}" for i in range(1, 7))
VALIDATION_IDS = tuple(f"V{i:02d}" for i in range(1, 7))
TRAINING_IDS = CORE_IDS + ANCHOR_IDS
ALL_RUN_IDS = TRAINING_IDS + VALIDATION_IDS


@dataclass(frozen=True)
class GateState:
    gate: str
    status: str
    reason: str


def run_input_path(root: Path, run_id: str) -> Path:
    if run_id not in ALL_RUN_IDS:
        raise ValueError(f"unknown run_id: {run_id}")
    return root / "runs" / run_id / "input.json"


def load_run_input(root: Path, run_id: str) -> dict:
    return read_json(run_input_path(root, run_id))


def select_runs(kind: str) -> tuple[str, ...]:
    k = kind.lower().strip()
    if k in {"train", "training"}:
        return TRAINING_IDS
    if k in {"validation", "sealed_validation", "sealed"}:
        return VALIDATION_IDS
    if k in {"all", "48"}:
        return ALL_RUN_IDS
    raise ValueError("kind must be training, validation, or all")


def ensure_training_only(run_ids: Iterable[str]) -> tuple[str, ...]:
    ids = tuple(run_ids)
    leaked = sorted(set(ids).intersection(VALIDATION_IDS))
    if leaked:
        raise RuntimeError("validation seal violation: training selection contains " + ", ".join(leaked))
    unknown = sorted(set(ids).difference(ALL_RUN_IDS))
    if unknown:
        raise RuntimeError("unknown run IDs: " + ", ".join(unknown))
    return ids


def repository_manifest(root: Path, *, exclude_dirs=("__pycache__", ".git")) -> dict:
    root = Path(root)
    entries = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part in exclude_dirs for part in rel.parts):
            continue
        # Exclude the manifest itself to keep regeneration deterministic.
        if rel.as_posix() == "manifests/repository_sha256.json":
            continue
        entries.append({
            "path": rel.as_posix(),
            "sha256": sha256_file(p),
            "bytes": p.stat().st_size,
        })
    return {"algorithm": "SHA-256", "file_count": len(entries), "files": entries}


def write_repository_manifest(root: Path, out: Path | None = None) -> Path:
    root = Path(root)
    if out is None:
        out = root / "manifests" / "repository_sha256.json"
    write_json(out, repository_manifest(root))
    return out


def deterministic_case_plan(root: Path, run_id: str, model_lock_path: Path | None = None) -> dict:
    root = Path(root)
    if model_lock_path is None:
        model_lock_path = root / "configs" / "model_lock.template.json"
    run = load_run_input(root, run_id)
    lock = read_json(model_lock_path)
    plan = {
        "plan_type": "DRY_RUN_CASE_PLAN",
        "run_id": run_id,
        "run_class": "SEALED_VALIDATION" if run_id in VALIDATION_IDS else "TRAINING",
        "input_sha256": sha256_file(run_input_path(root, run_id)),
        "model_lock_sha256": sha256_file(model_lock_path),
        "model_lock_resolved": not bool(unresolved_lock_fields(lock)),
        "unresolved_model_lock_fields": unresolved_lock_fields(lock),
        "stage_a": {
            "adapter": "LSDynaVivaPlusAdapter",
            "real_execution_allowed": False,
            "requires": ["VIVAPLUS_ROOT", "LSDYNA_BIN", "BALL_MODEL_ROOT"],
        },
        "stage_b": {
            "adapter": "FEBioBrainAdapter",
            "real_execution_allowed": False,
            "requires": ["FEBIO_BIN", "BRAIN_MODEL_ROOT"],
        },
        "locked_run_input": run,
    }
    return plan


def gate_states(root: Path, model_lock_path: Path | None = None) -> list[GateState]:
    root = Path(root)
    if model_lock_path is None:
        model_lock_path = root / "configs" / "model_lock.template.json"
    lock = read_json(model_lock_path)
    unresolved = unresolved_lock_fields(lock)

    states = [GateState("G0_LOCK", "BLOCKED" if unresolved else "PASS",
                        "model lock has unresolved fields" if unresolved else "model lock complete")]

    # G1 = locked inputs/controller invariants. Caller should separately run validate; here we verify presence.
    present = all(run_input_path(root, rid).exists() for rid in ALL_RUN_IDS)
    states.append(GateState("G1_INPUTS", "PASS" if present else "BLOCKED",
                            "48 run input files present" if present else "missing locked run input files"))

    stage_a_complete = all((root / "runs" / rid / "derived" / "head_kinematics.csv").exists() for rid in TRAINING_IDS)
    states.append(GateState("G2_STAGE_A", "PASS" if stage_a_complete else "PENDING",
                            "42 training kinematics present" if stage_a_complete else "awaiting real Stage-A training outputs"))

    stage_b_complete = all((root / "runs" / rid / "derived" / "fields" / "stage_b_complete.json").exists() for rid in TRAINING_IDS)
    states.append(GateState("G3_STAGE_B", "PASS" if stage_b_complete else "PENDING",
                            "42 training intracranial outputs present" if stage_b_complete else "awaiting real Stage-B training outputs"))

    endpoints_complete = all((root / "runs" / rid / "derived" / "endpoints.json").exists() for rid in TRAINING_IDS)
    states.append(GateState("G4_ENDPOINTS", "PASS" if endpoints_complete else "PENDING",
                            "42 endpoint files present" if endpoints_complete else "awaiting computed endpoints"))

    qc_files = [root / "runs" / rid / "qc.json" for rid in TRAINING_IDS]
    qc_present = all(p.exists() for p in qc_files)
    qc_statuses = []
    if qc_present:
        for p in qc_files:
            try:
                qc_statuses.append(read_json(p).get("overall_status", "NOT_EVALUATED"))
            except Exception:
                qc_statuses.append("INVALID")
    qc_complete = qc_present and all(x == "PASS" for x in qc_statuses)
    if qc_complete:
        qc_reason = "42/42 training QC files PASS"
    elif qc_present:
        qc_reason = "QC templates/results present but one or more are not PASS"
    else:
        qc_reason = "missing QC files"
    states.append(GateState("G5_QC", "PASS" if qc_complete else "PENDING", qc_reason))

    surrogate_freeze = root / "manifests" / "surrogate_freeze.json"
    states.append(GateState("G6_SURROGATE_FREEZE", "PASS" if surrogate_freeze.exists() else "PENDING",
                            "surrogate freeze present" if surrogate_freeze.exists() else "surrogate not frozen"))

    validation_report = root / "manifests" / "validation_report.json"
    states.append(GateState("G7_VALIDATION", "PASS" if validation_report.exists() else "PENDING",
                            "validation report present" if validation_report.exists() else "sealed validation not completed"))

    ppim_lock = root / "manifests" / "ppim_freeze.json"
    states.append(GateState("G8_PPIM_LOCK", "PASS" if ppim_lock.exists() else "PENDING",
                            "PPIM freeze present" if ppim_lock.exists() else "PPIM not frozen"))
    return states


def write_case_plans(root: Path, out_dir: Path, kind: str = "training") -> list[Path]:
    root = Path(root)
    out_dir = Path(out_dir)
    ids = select_runs(kind)
    if kind.lower() in {"train", "training"}:
        ensure_training_only(ids)
    paths = []
    for rid in ids:
        p = out_dir / f"{rid}.case_plan.json"
        write_json(p, deterministic_case_plan(root, rid))
        paths.append(p)
    return paths


def gates_as_dict(states: list[GateState]) -> list[dict]:
    return [asdict(s) for s in states]
