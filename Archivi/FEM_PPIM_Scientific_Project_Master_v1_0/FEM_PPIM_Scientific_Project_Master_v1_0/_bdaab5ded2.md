# Codex acceptance checklist

## Controller
- [ ] `pytest -q` passes
- [ ] 48/48 run JSONs validate
- [ ] validation seal tests pass
- [ ] unresolved model lock blocks real execution

## Stage A
- [ ] exact VIVA+ release detected and hashed
- [ ] unit system checked mm/ms/kg
- [ ] official recommended control cards included or deviation documented
- [ ] ball model validation report passes/limited status propagated
- [ ] head-CG mapping verified against VIVA+ metadata
- [ ] contact_x derived from mesh, not guessed
- [ ] training launcher cannot select V-runs
- [ ] skull kinematics CSV passes contract
- [ ] energy/added-mass/contact QA stored

## Stage B
- [ ] FEBio version/model/materials/fibre source locked
- [ ] rigid-motion sanity case passes
- [ ] Stage-A→Stage-B coordinate/units test passes
- [ ] portable fields extracted with metadata

## Surrogate/PPIM
- [ ] POD fitted only on 42 training runs
- [ ] surrogate selected/frozen before V-output access
- [ ] V predictions hashed before V simulations opened
- [ ] validation predictions are frozen and hashed before V outputs are opened
- [ ] validation report generated from frozen predictions vs V outputs
- [ ] PPIM command blocked if validation fails
- [ ] PPIM and uncertainty are separate outputs

## Scientific integrity
- [ ] primary PPIM independent of future dMRI abnormality map
- [ ] Clinical Holdout still sealed at PPIM lock
- [ ] synthetic outputs clearly labelled
- [ ] no PHI in repository
