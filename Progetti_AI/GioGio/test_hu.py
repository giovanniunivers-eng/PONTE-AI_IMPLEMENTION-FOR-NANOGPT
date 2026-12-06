import pydicom
from pathlib import Path

data_dir = Path(r"D:\Progetti_AI\Codex_DICOM")
series_uid = "1.2.840.113619.2.428.3.163578213.787.1790845450.366.4"

print("Cerca prima fetta della serie STANDARD...")
for p in data_dir.rglob("*"):
    if p.is_file():
        try:
            ds = pydicom.dcmread(p)
            if getattr(ds, "SeriesInstanceUID", None) == series_uid:
                raw = ds.pixel_array
                slope = float(getattr(ds, "RescaleSlope", 1.0))
                intercept = float(getattr(ds, "RescaleIntercept", 0.0))
                hu = raw.astype(float) * slope + intercept
                
                print(f"\nFile: {p.name}")
                print(f"BitsStored: {ds.get('BitsStored')}, BitsAllocated: {ds.get('BitsAllocated')}")
                print(f"PixelPaddingValue: {ds.get('PixelPaddingValue', 'Assente')}")
                print(f"RescaleSlope: {slope}, RescaleIntercept: {intercept}")
                print(f"Raw Pixel: min={raw.min()}, max={raw.max()}, dtype={raw.dtype}")
                print(f"Calcolati HU: min={hu.min()}, max={hu.max()}")
                break
        except Exception:
            continue
