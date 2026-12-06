# Codex handoff — exact implementation mission

## Mission
Turn this repository into a reproducible execution pipeline that can:
1. Validate the 48 locked run inputs.
2. Build Stage-A LS-DYNA cases from a locked VIVA+ 50M-standing model plus a validated deformable football model.
3. Execute **training runs only** (C01–C36, A01–A06) and extract skull 6-DOF kinematics and QA metrics.
4. Generate Stage-B FEBio cases from those kinematics and extract intracranial fields.
5. Compute preregistered scalar/spatial endpoints.
6. Fit POD + surrogate on training data only.
7. Freeze the surrogate; then execute/predict V01–V06 and evaluate validation.
8. If validation passes, build Monte Carlo PPIM + uncertainty maps.
9. Export machine-readable reports for later blinded comparison with dMRI.

## Phase order
Implement phases in `tasks/IMPLEMENTATION_ROADMAP.yaml`. Do not skip gates.

## First command
```bash
python -m femppim.cli inspect-env
```
It must report missing external assets without failing mysteriously.

## Expected external assets (NOT included)
- VIVA+ release directory (`VIVAPLUS_ROOT`)
- LS-DYNA solver executable (`LSDYNA_BIN`) and valid license configuration
- validated deformable football model/calibration files (`BALL_MODEL_ROOT`)
- FEBio executable (`FEBIO_BIN`)
- brain model mesh/material files (`BRAIN_MODEL_ROOT`)

## Critical architecture clarification
There are **two fibre-orientation analyses**:
- **Primary confirmatory PPIM:** must use fibre orientation locked independently of future microstructural abnormality maps (e.g. validated atlas/generic orientation or pre-existing locked data).
- **Secondary subject-specific AFS:** may project strain onto future subject-specific dMRI fibre orientation, but is explicitly secondary and cannot replace the primary endpoint.

## Completion definition
The implementation is complete only when:
- all unit tests pass;
- `validate` passes 48/48;
- V01–V06 seal is enforced by code;
- a dry-run produces deterministic decks/manifests without solver execution;
- solver adapters fail clearly when external assets are missing;
- mock PPIM demo runs end-to-end and is unmistakably synthetic;
- real-result commands cannot run unless model-lock fields are resolved.
