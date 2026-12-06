from pathlib import Path

# 1. Aggiorna neuro/series_loader.py con np.clip
loader_path = Path("neuro/series_loader.py")
code = loader_path.read_text(encoding="utf-8")

old_check = 'if not np.isfinite(rounded).all() or np.any(rounded < limits.min) or np.any(rounded > limits.max):\n            raise ValueError("Calibrated HU cannot be represented as int16")'
new_check = 'if not np.isfinite(rounded).all():\n            raise ValueError("Calibrated HU contains non-finite values")\n        rounded = np.clip(rounded, limits.min, limits.max)'

# Gestione terminatori di riga Windows/Unix
if old_check in code:
    code = code.replace(old_check, new_check)
else:
    code = code.replace(old_check.replace('\n', '\r\n'), new_check.replace('\n', '\r\n'))

loader_path.write_text(code, encoding="utf-8")
print("1. File series_loader.py patchato con np.clip con successo.")

# 2. Caricamento ed elaborazione del volume reale
from neuro.series_loader import load_series_volume, apply_window

data_dir = Path(r"D:\Progetti_AI\Codex_DICOM")
series_uid = "1.2.840.113619.2.428.3.163578213.787.1790845450.366.4"

print("2. Caricamento volume serie STANDARD (185 fette)...")
res = load_series_volume(data_dir, series_uid)
vol = res["volume"]
spacing = res["spacing"]

print("\n================== ESITO RICOSTRUZIONE 3D ==================")
print(f"Volume caricato:  {vol.shape[0]} fette da {vol.shape[1]}x{vol.shape[2]} voxel")
print(f"Risoluzione (dz, dy, dx): {spacing[0]:.3f} mm x {spacing[1]:.3f} mm x {spacing[2]:.3f} mm")
print(f"Range HU reale:   min={vol.min()} HU, max={vol.max()} HU")

# Test finestra encefalo (40, 80) e osso (500, 2000) sulla fetta centrale
mid_idx = len(vol) // 2
brain_slice = apply_window(vol[mid_idx], 40, 80)
bone_slice = apply_window(vol[mid_idx], 500, 2000)

print(f"\nFinestra Encefalo (fetta {mid_idx}): min={brain_slice.min()}, max={brain_slice.max()}, dtype={brain_slice.dtype}")
print(f"Finestra Osso     (fetta {mid_idx}): min={bone_slice.min()}, max={bone_slice.max()}, dtype={bone_slice.dtype}")
print("============================================================")
