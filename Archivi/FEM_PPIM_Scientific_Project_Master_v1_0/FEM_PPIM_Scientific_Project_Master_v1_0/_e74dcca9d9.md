# Endpoint and PPIM specification

## Scalar endpoints per run
- PLA, PRA, PRV
- MPS95, MPSR95
- AFS95, AFSR95
- CSDM 0.10 / 0.15 / 0.20 / 0.25
- Pmax, Pmin, VMS95
- hotspot top 1/5/10/20% volume and centroid

## PPIM
PPIM is computed only after sealed validation passes.
For field `F_j(x)` and threshold `T`:

`PPIM_F,T(x) = mean_j [ F_j(x) > T ]`.

Thresholds are fixed in `config/thresholds.json`.

## Consensus
Do not use arbitrary weights. Convert each PPIM family to within-brain percentile/rank and use the median rank across preregistered families.

## Uncertainty
Export uncertainty separately from prediction. Never encode low prediction and high uncertainty with the same visual quantity.
