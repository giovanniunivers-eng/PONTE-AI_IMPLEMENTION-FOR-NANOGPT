from pathlib import Path
from PIL import Image
from neuro.series_loader import load_series_volume, apply_window

data_dir = Path(r"D:\Progetti_AI\Codex_DICOM")
series_uid = "1.2.840.113619.2.428.3.163578213.787.1790845450.366.4"
out_dir = Path(r"D:\Progetti_AI\GioGio\anteprime")
out_dir.mkdir(exist_ok=True)

print("Caricamento volume in corso...")
res = load_series_volume(data_dir, series_uid)
vol = res["volume"]

# Fetta mediana (piano dei ventricoli laterali e terzo ventricolo)
slice_idx = 92
raw_slice = vol[slice_idx]

brain_img = apply_window(raw_slice, window_center=40, window_width=80)
bone_img = apply_window(raw_slice, window_center=500, window_width=2000)

path_brain = out_dir / f"fetta_{slice_idx}_encefalo.png"
path_bone = out_dir / f"fetta_{slice_idx}_osso.png"

Image.fromarray(brain_img).save(path_brain)
Image.fromarray(bone_img).save(path_bone)

print(f"\nImmagini salvate con successo in: {out_dir}")
print(f"1. Finestra Encefalo: {path_brain.name}")
print(f"2. Finestra Osso:     {path_bone.name}")
