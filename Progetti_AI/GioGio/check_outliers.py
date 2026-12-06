import pydicom
import numpy as np
from pathlib import Path

data_dir = Path(r"D:\Progetti_AI\Codex_DICOM")
series_uid = "1.2.840.113619.2.428.3.163578213.787.1790845450.366.4"

limits = np.iinfo(np.int16)
outliers = []

for p in sorted(data_dir.rglob("*")):
    if not p.is_file():
        continue
    try:
        ds = pydicom.dcmread(p)
        if getattr(ds, "SeriesInstanceUID", "") == series_uid:
            raw = ds.pixel_array
            slope = float(getattr(ds, "RescaleSlope", 1.0))
            intercept = float(getattr(ds, "RescaleIntercept", 0.0))
            hu = np.rint(raw.astype(np.float64) * slope + intercept)
            
            h_min, h_max = float(hu.min()), float(hu.max())
            if h_min < limits.min or h_max > limits.max or not np.isfinite(hu).all():
                outliers.append((p.name, h_min, h_max, int(raw.min()), int(raw.max()), str(raw.dtype)))
    except Exception:
        continue

if outliers:
    print(f"Fette fuori scala int16 trovate: {len(outliers)}")
    for name, hmin, hmax, rmin, rmax, rtype in outliers[:5]:
        print(f"  {name}: HU=[{hmin}, {hmax}], Raw=[{rmin}, {rmax}] ({rtype})")
else:
    print("Nessun pixel grezzo supera i limiti standard.")
