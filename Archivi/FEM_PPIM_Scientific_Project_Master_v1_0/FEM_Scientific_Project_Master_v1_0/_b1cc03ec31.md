# System architecture

## Data flow

`locked run input` → **Stage A** impact → `skull_kinematics.csv` → **Stage B** intracranial dynamics → portable fields HDF5/VTK → endpoint computation → POD → surrogate → sealed validation → Monte Carlo → PPIM/uncertainty.

### Stage A — global impact
Preferred stack: **VIVA+ 50M-standing + LS-DYNA explicit**.

Responsibilities:
- deformable football/face contact;
- whole head-neck inertial response;
- contact force-time history;
- head-CG translations/rotations, velocities and accelerations;
- energy/mass-scaling QA.

Do not rely on Stage-A brain fields as the confirmatory intracranial model unless explicitly validated for the chosen metrics.

### Stage B — intracranial model
Preferred stack: **FEBio** with a locked brain model.

Input: 6-DOF skull motion from Stage A.
Output: MPS, MPSR, AFS, AFSR, pressure and stress fields.

### Why two stages
It separates the high-contact global mechanics from the high-fidelity intracranial material/fibre model, and allows independent validation and replacement of either stage.

## State machine
`G0_LOCK → G1_INPUTS → G2_STAGE_A → G3_STAGE_B → G4_ENDPOINTS → G5_QC → G6_SURROGATE_FREEZE → G7_VALIDATION → G8_PPIM_LOCK`.

Any failure blocks downstream confirmatory analysis.
