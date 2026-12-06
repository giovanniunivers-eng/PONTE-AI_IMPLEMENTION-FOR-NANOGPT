# FEM–PPIM Codex Implementation Package v1.2

Implementation handoff for a preregistered, falsifiable computational biomechanics → PPIM → neuroimaging workflow.

## What this package is
A software/specification package for implementing the computational pipeline. It contains the locked 48-run matrix, run JSONs, schemas, QA contracts, solver-adapter interfaces, post-processing code, mock tests, and documentation.

## What this package is NOT
- It does **not** contain solved FEM results.
- It does **not** contain patient MRI/DICOM data or direct identifiers.
- It does **not** prove traumatic brain injury or causality.
- Synthetic demo outputs are for software testing only and are explicitly labelled `SYNTHETIC`.

## Primary architecture
1. **Stage A:** VIVA+ 50M-standing + LS-DYNA explicit (preferred) for deformable football → face/head/neck impact and 6-DOF skull kinematics.
2. **Stage B:** FEBio subject/generic brain model driven by Stage-A skull kinematics for intracranial MPS/MPSR/AFS/AFSR fields.
3. **Surrogate:** POD/PCA + Gaussian-process family (selection restricted to training set).
4. **Validation:** V01–V06 remain sealed until the surrogate is frozen.
5. **PPIM:** Monte Carlo uncertainty propagation only after validation passes.

## Start here
Read in this order:
1. `AGENTS.md`
2. `CODEX_START_HERE.md`
3. `docs/00_SYSTEM_ARCHITECTURE.md`
4. `docs/01_SCIENTIFIC_GUARDRAILS.md`
5. `tasks/IMPLEMENTATION_ROADMAP.yaml`
6. `configs/model_lock.template.json`

## Quick software-only verification
```bash
python -m pip install -e .[dev]
python -m femppim.cli validate
pytest -q
python -m femppim.cli mock-demo --out demo_output
```

The mock demo never calls a solver and must never be interpreted as scientific output.

## Offline verification
If editable installation tries to access the Internet, use:
```bash
bash tools/bootstrap_offline.sh
```

See `VALIDATION_REPORT.md` for the self-test status.


## v1.2 additions
- official external-asset acquisition plan and safe downloader/locker;
- VIVA+ release inspector for main key, output metadata and postprocess definitions;
- deterministic Stage-A wrapper generator contract;
- sign-continuous quaternion → relative rotation-vector conversion;
- FEBio 6-DOF skull-motion XML fragment generator using documented rigid-body BCs;
- new unit tests for asset dry-run, VIVA+ discovery and Stage-B motion generation.
