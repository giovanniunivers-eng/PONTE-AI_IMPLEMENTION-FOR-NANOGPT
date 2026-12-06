from __future__ import annotations
from typing import Tuple, Dict, Any, Optional
import numpy as np
from scipy.ndimage import (
    zoom,
    gaussian_filter,
    binary_opening,
    binary_erosion,
    binary_dilation,
    binary_fill_holes,
    label,
)


class FLAIRVolumeProcessor:
    def __init__(self, volume: np.ndarray, spacing: Tuple[float, float, float] = (4.0, 0.45, 0.45)):
        if volume.ndim != 3:
            raise ValueError(f"Expected 3D MRI volume, got shape {volume.shape}")
        self.raw_volume = volume.astype(np.float32)
        self.dz, self.dy, self.dx = spacing
        self.iso_spacing = (1.0, 1.0, 1.0)
        self.iso_volume: Optional[np.ndarray] = None
        self.brain_mask: Optional[np.ndarray] = None
        self.corrected_volume: Optional[np.ndarray] = None
        self.norm_volume: Optional[np.ndarray] = None
        self.z_score_volume: Optional[np.ndarray] = None
        self.ventricle_mask: Optional[np.ndarray] = None
        self.wmh_mask: Optional[np.ndarray] = None
        self.metrics: Dict[str, Any] = {}

    def resample_isotropic(self, target_voxel_mm: float = 1.0) -> np.ndarray:
        zf = (self.dz / target_voxel_mm, self.dy / target_voxel_mm, self.dx / target_voxel_mm)
        self.iso_volume = zoom(self.raw_volume, zoom=zf, order=3, prefilter=True)
        self.iso_spacing = (target_voxel_mm, target_voxel_mm, target_voxel_mm)
        return self.iso_volume

    def extract_brain_mask(self) -> np.ndarray:
        if self.iso_volume is None:
            self.resample_isotropic()
        vol = self.iso_volume
        p15, p85 = np.percentile(vol, (15, 85))
        if p15 > 0.25 * p85:
            self.brain_mask = np.ones_like(vol, dtype=bool)
            return self.brain_mask
        fg = binary_fill_holes(vol > max(float(np.percentile(vol, 18)), 0.15 * float(p85)))
        lbl, num = label(binary_erosion(fg, iterations=2))
        if num > 0:
            sizes = [np.count_nonzero(lbl == i) for i in range(1, num + 1)]
            core = lbl == (int(np.argmax(sizes)) + 1)
            self.brain_mask = binary_dilation(core, iterations=2) & fg
        else:
            self.brain_mask = fg
        return self.brain_mask

    def apply_bias_field_correction(self) -> np.ndarray:
        if self.brain_mask is None:
            self.extract_brain_mask()
        vol, mask = self.iso_volume, self.brain_mask
        b_vals = vol[mask]
        if len(b_vals) == 0:
            self.corrected_volume = vol.copy()
            return self.corrected_volume
        med = float(np.median(b_vals))
        log_vol = np.log(np.maximum(vol, 1e-3))
        est = np.full_like(log_vol, np.log(max(med, 1e-3)))
        est[mask] = log_vol[mask]
        corr = np.exp(log_vol - gaussian_filter(est, sigma=(8.0, 12.0, 12.0))) * med
        corr[~mask] = 0.0
        self.corrected_volume = corr.astype(np.float32)
        return self.corrected_volume

    def normalize_signal(self) -> np.ndarray:
        if self.corrected_volume is None:
            self.apply_bias_field_correction()
        vol, mask = self.corrected_volume, self.brain_mask
        fg_v = vol[mask] if np.any(mask) else vol.ravel()
        p1, p99 = np.percentile(fg_v, (1, 99))
        norm = np.zeros_like(vol, dtype=np.float32)
        norm[mask] = np.clip((vol[mask] - p1) / (p99 - p1 + 1e-8), 0.0, 1.5)
        self.norm_volume = norm
        return self.norm_volume

    def segment_structures(self) -> Dict[str, Any]:
        if self.norm_volume is None:
            self.normalize_signal()
        vol, mask = self.norm_volume, self.brain_mask
        inner = binary_erosion(mask, iterations=4) if np.count_nonzero(mask) > 5000 else mask
        if np.count_nonzero(inner) < 50:
            inner = mask
        zd, yd, xd = vol.shape
        roi = (
            slice(int(zd * 0.18), int(zd * 0.82)),
            slice(int(yd * 0.20), int(yd * 0.80)),
            slice(int(xd * 0.20), int(xd * 0.80)),
        )
        st = np.ones((2, 2, 2), dtype=bool)
        lbl, num = label(binary_opening(inner & (vol < 0.20), structure=st))
        vent = np.zeros_like(vol, dtype=bool)
        for i in range(1, num + 1):
            c = lbl == i
            if np.count_nonzero(c) > 80 and np.any(c[roi]):
                vent |= c
        nawm = inner & (~vent)
        na_v = vol[nawm]
        mu = float(np.median(na_v)) if len(na_v) else 0.5
        mad = (float(np.median(np.abs(na_v - mu))) * 1.4826 + 1e-6) if len(na_v) else 0.1
        z_map = np.zeros_like(vol, dtype=np.float32)
        z_map[nawm] = (vol[nawm] - mu) / mad
        self.z_score_volume = z_map
        wmh = binary_opening(nawm & ((z_map > 2.3) | (vol > 0.75)), structure=st)
        self.ventricle_mask, self.wmh_mask = vent, wmh
        vox_cm3 = (self.iso_spacing[0] * self.iso_spacing[1] * self.iso_spacing[2]) / 1000.0
        self.metrics = {
            "ventricle_volume_cm3": round(float(np.count_nonzero(vent) * vox_cm3), 2),
            "wmh_hyperintensity_volume_cm3": round(float(np.count_nonzero(wmh) * vox_cm3), 2),
            "mean_lesion_zscore": round(float(np.mean(z_map[wmh])), 2) if np.any(wmh) else 0.0,
            "isotropic_dimensions": list(vol.shape),
        }
        return self.metrics
