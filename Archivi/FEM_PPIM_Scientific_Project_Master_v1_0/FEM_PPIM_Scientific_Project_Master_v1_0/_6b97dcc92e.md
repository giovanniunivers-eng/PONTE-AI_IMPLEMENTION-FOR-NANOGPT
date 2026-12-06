# External asset acquisition plan — G0 preparation

This document lists **candidate** external resources and exact locking steps. Nothing in this file constitutes a model lock until the real files are present locally and hashed.

## Stage A — VIVA+

### Candidate family
- VIVA+ Human Body Model
- variant required by protocol: **50M-standing**
- solver family: LS-DYNA explicit

### Current release guidance
Official VIVA+ documentation identifies the 2.0.x line as current. `v2.0.1` is the Euro NCAP CP550-qualified release; `v2.0.2` is documented as a minor update fixing element formatting and PIPER compatibility.

### Lock rule
Do **not** set `vivaplus_release` until an exact archive/repository snapshot is available locally.
When acquired:
1. store the release outside the de-identified repository under `external_models/` or another controlled path;
2. record release/tag/record ID;
3. identify the 50M-standing main `.key` path from the actual files;
4. identify recommended control cards from the actual release;
5. hash every file used by Stage A;
6. record the aggregate manifest hash in `configs/model_lock.locked.json`;
7. discover head-CG output mapping and facial contact surface from the actual model metadata, never by guessing IDs.

### License
Official VIVA+ documentation states the model is released under GNU LGPL v3. Preserve license notices when handling or redistributing the model.

## Stage A — LS-DYNA

LS-DYNA is not vendored in this repository. A real execution environment must provide:
- exact executable path;
- exact build/version;
- license environment;
- CPU/precision settings used for the runs.

The controller must continue to refuse real execution until these are locked.

## Football model

The football model is an independent validation object. Before real Stage-A runs:
- identify the actual shell/solid/air representation;
- lock diameter/mass/pressure implementation;
- calibrate against published force/deformation/contact-time targets relevant to football impact;
- create a calibration report with PASS/LIMITED/FAIL status;
- hash the complete ball model.

No football material parameters may be inferred silently.

## Stage B — FEBio

### Candidate solver
Official FEBio GitHub releases currently list **FEBio 4.13** as the latest release. The source code is MIT-licensed; distributed binaries may have separate licensing terms.

### Lock rule
Do **not** set the solver version merely from this document. Lock only after one of these is present locally:
- FEBio 4.13 binary with verified executable/version output; or
- a source build from the exact v4.13 tag/commit, with build manifest.

Record:
- solver version;
- executable/build hash;
- compiler/build options when built from source;
- plugin/config requirements.

## Stage B — brain model

Required before real execution:
- brain mesh and mesh hash;
- skull boundary set;
- material model and calibrated material parameters;
- primary fibre orientation source that is independent of future confirmatory dMRI abnormality maps;
- validated mapping of Stage-A six-DOF skull kinematics to Stage-B boundary conditions.

The future subject-specific dMRI orientation may be used only in the preregistered **secondary** analysis.

## G0 acceptance checklist

G0 may become PASS only when all fields required for the executed stages are locally resolved and hashed:
- VIVA+ exact release + 50M-standing main file
- VIVA+ control/output/contact/head mapping
- LS-DYNA build/license
- validated football model + calibration status
- neck-state Low/Mid/High validated implementation
- FEBio exact version/build
- Stage-B brain model/materials/boundaries/fibre source

Until then the correct state is **BLOCKED**, not failure.
