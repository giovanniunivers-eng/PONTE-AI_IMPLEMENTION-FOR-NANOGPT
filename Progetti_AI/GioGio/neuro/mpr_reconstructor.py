"""Multi-Planar Reconstruction (MPR) engine with voxel anisotropy compensation."""
from __future__ import annotations
from typing import Tuple, Dict
import numpy as np
try:
    from scipy.ndimage import zoom
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False

WINDOW_PRESETS: Dict[str, Tuple[float, float]] = {
    "brain": (40.0, 80.0),
    "subdural": (75.0, 150.0),
    "stroke": (32.0, 8.0),
    "bone": (500.0, 2000.0),
    "soft_tissue": (50.0, 350.0)
}

class MPRReconstructor:
    def __init__(self, volume: np.ndarray, spacing: Tuple[float, float, float] = (0.625, 0.338, 0.338)):
        if volume.ndim != 3:
            raise ValueError(f"Expected 3D volume (Z, Y, X), got shape {volume.shape}")
        self.volume = volume
        self.spacing = spacing
        self.dz, self.dy, self.dx = spacing
        self.z_scale = float(self.dz / self.dy)

    @staticmethod
    def apply_window(image: np.ndarray, level: float, width: float) -> np.ndarray:
        lower = level - (width / 2.0)
        upper = level + (width / 2.0)
        clipped = np.clip(image, lower, upper)
        if upper == lower:
            return np.zeros_like(clipped, dtype=np.uint8)
        norm = ((clipped - lower) / (upper - lower)) * 255.0
        return norm.astype(np.uint8)

    def apply_preset(self, image: np.ndarray, preset_name: str) -> np.ndarray:
        name = preset_name.lower()
        if name not in WINDOW_PRESETS:
            raise KeyError(f"Preset '{preset_name}' unknown. Available: {list(WINDOW_PRESETS.keys())}")
        level, width = WINDOW_PRESETS[name]
        return self.apply_window(image, level=level, width=width)

    def get_axial(self, z_idx: int) -> np.ndarray:
        return self.volume[z_idx, :, :]

    def get_coronal(self, y_idx: int, correct_anisotropy: bool = True) -> np.ndarray:
        slice_2d = self.volume[:, y_idx, :]
        if not correct_anisotropy or np.isclose(self.z_scale, 1.0):
            return slice_2d
        return self._resample_z(slice_2d)

    def get_sagittal(self, x_idx: int, correct_anisotropy: bool = True) -> np.ndarray:
        slice_2d = self.volume[:, :, x_idx]
        if not correct_anisotropy or np.isclose(self.z_scale, 1.0):
            return slice_2d
        return self._resample_z(slice_2d)

    def _resample_z(self, slice_2d: np.ndarray) -> np.ndarray:
        if HAS_SCIPY:
            return zoom(slice_2d, (self.z_scale, 1.0), order=1)
        orig_z, width = slice_2d.shape
        new_z = int(round(orig_z * self.z_scale))
        orig_indices = np.linspace(0, orig_z - 1, orig_z)
        target_indices = np.linspace(0, orig_z - 1, new_z)
        out = np.zeros((new_z, width), dtype=slice_2d.dtype)
        for col in range(width):
            out[:, col] = np.interp(target_indices, orig_indices, slice_2d[:, col])
        return out
