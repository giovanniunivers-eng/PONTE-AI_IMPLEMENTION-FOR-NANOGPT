# PPIMResearchInterface — 3D Slicer scripted-module scaffold

This folder is an implementation target, not a validated clinical device.

The Slicer UI must call `femppim.interface_core` for state transitions and concordance math rather than reimplementing scientific logic in widgets.

## Required panels
- axial/sagittal/coronal synchronized views;
- 3D tract/brain view;
- Layer 0 anatomy;
- Layer 1 PPIM-MPS/MPSR/AFS/Consensus;
- Layer 2 uncertainty;
- Layer 3 dMRI normative deviation;
- Layer 4 concordance/conjunction;
- tract fingerprint and tract profile;
- protocol integrity/QC panel.

## State lock
The extension starts in P. It may only transition P→D→C→H→F. Clinical Holdout controls are disabled before H. Function controls are disabled before F.

## Confirmatory vs exploratory
Free threshold sliders must be placed in an `EXPLORATORY` section and must never overwrite preregistered confirmatory results.
