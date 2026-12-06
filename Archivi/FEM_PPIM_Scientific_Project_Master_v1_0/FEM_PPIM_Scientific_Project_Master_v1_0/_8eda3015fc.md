# Execution Runbook — v1.2

This is the operational sequence after external assets become available. Commands stop rather than guess.

## 0. Software verification
```bash
make test
make validate
make gates
```

## 1. Acquire/inspect VIVA+ on a networked machine
```bash
PYTHONPATH=src python tools/acquire_assets.py vivaplus-2.0.1 --allow-network --extract
PYTHONPATH=src python tools/inspect_vivaplus.py external_models/vivaplus-v2.0.1
```
Review the report. Do not auto-select a face contact set from string matching alone.

## 2. Provide external assets
Set:
```bash
export VIVAPLUS_ROOT=/path/to/vivaplus
export LSDYNA_BIN=/path/to/ls-dyna
export BALL_MODEL_ROOT=/path/to/validated_ball
export FEBIO_BIN=/path/to/febio4
export BRAIN_MODEL_ROOT=/path/to/locked_brain_model
```
Create the reviewed contracts from templates:
- `configs/stage_a_mapping.reviewed.json`
- `configs/neck_state_mapping.locked.json`
- `$BALL_MODEL_ROOT/ball_model_contract.json`
- `$BRAIN_MODEL_ROOT/brain_model_contract.json`

## 3. Build and finalize G0 lock
```bash
PYTHONPATH=src python tools/build_model_lock_candidate.py
# review every candidate field
PYTHONPATH=src python tools/finalize_model_lock.py --reviewed-by <reviewer> --review-note '<note>'
PYTHONPATH=src python -m femppim.cli gate-status
```

## 4. Stage A training only
```bash
PYTHONPATH=src python -m femppim.cli prepare-stage-a --kind training
PYTHONPATH=src python -m femppim.cli execute-stage-a --kind training       # dry-run command plan
PYTHONPATH=src python -m femppim.cli execute-stage-a --kind training --real
```
Run the locked VIVA+/Dynasaur extractor to produce `runs/<id>/derived/head_kinematics.csv`, then validate every CSV.

## 5. Stage B training
```bash
PYTHONPATH=src python -m femppim.cli prepare-stage-b --kind training
PYTHONPATH=src python -m femppim.cli execute-stage-b --kind training       # dry-run
PYTHONPATH=src python -m femppim.cli execute-stage-b --kind training --real
```
Extract portable MPS/MPSR/AFS fields into `runs/<id>/derived/fields/` and finish QC.

## 6. Surrogate freeze
```bash
PYTHONPATH=src python -m femppim.cli fit-surrogate
```
This reads only C01–C36/A01–A06.

## 7. Freeze V predictions BEFORE running V cases
```bash
PYTHONPATH=src python -m femppim.cli freeze-validation-predictions
```
Only now may V01–V06 be executed. Real validation execution is blocked in code before this freeze exists.

## 8. Validation FEM
```bash
PYTHONPATH=src python -m femppim.cli prepare-stage-a --kind validation
PYTHONPATH=src python -m femppim.cli execute-stage-a --kind validation --real
PYTHONPATH=src python -m femppim.cli prepare-stage-b --kind validation
PYTHONPATH=src python -m femppim.cli execute-stage-b --kind validation --real
PYTHONPATH=src python -m femppim.cli score-validation
```
If validation fails, **STOP PPIM** and expand training without relabeling V01–V06.

## 9. PPIM
Provide a frozen field-specific threshold JSON. Then:
```bash
PYTHONPATH=src python -m femppim.cli build-ppim --thresholds-json '<json>' --n 500000
```
Freeze/hash PPIM before confirmatory dMRI unblinding.

## 10. Imaging handoff
The imaging team processes dMRI independently. Only after both PPIM and dMRI deviation maps are frozen may the interface transition to Concordance state C. Clinical Holdout remains locked until H, function until F.
