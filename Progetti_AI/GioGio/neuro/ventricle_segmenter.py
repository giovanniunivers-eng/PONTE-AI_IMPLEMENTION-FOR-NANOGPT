"""Ventricular system segmentation module using HU thresholding and 3D connected components."""
from __future__ import annotations
from typing import Tuple, Dict, Any, Optional
import numpy as np
from scipy.ndimage import label, binary_opening, binary_closing

class VentricleSegmenter:
    def __init__(
        self,
        volume: np.ndarray,
        spacing: Tuple[float, float, float] = (0.625, 0.338, 0.338),
        hu_range: Tuple[float, float] = (0.0, 18.0)
    ):
        if volume.ndim != 3:
            raise ValueError(f"Expected 3D volume, got shape {volume.shape}")
        self.volume = volume
        self.dz, self.dy, self.dx = spacing
        self.voxel_volume_cm3 = (self.dz * self.dy * self.dx) / 1000.0
        self.hu_min, self.hu_max = hu_range
        self.mask: Optional[np.ndarray] = None
        self.metrics: Dict[str, Any] = {}

    def segment(
        self,
        min_vol_cm3: float = 1.0,
        max_vol_cm3: float = 120.0
    ) -> np.ndarray:
        # 1. Filtro Hounsfield range LCR (Liquido Cefalorachidiano)
        raw_mask = (self.volume >= self.hu_min) & (self.volume <= self.hu_max)
        
        # 2. Pulizia morfologica 3D (rimozione rumore isolato e chiusura forami)
        structure = np.ones((3, 3, 3), dtype=bool)
        cleaned = binary_opening(raw_mask, structure=structure)
        cleaned = binary_closing(cleaned, structure=structure)

        # 3. Componenti connesse 3D nello spazio volumetrico
        labeled_array, num_features = label(cleaned, structure=structure)
        if num_features == 0:
            self.mask = np.zeros_like(self.volume, dtype=bool)
            self.metrics = {"ventricle_volume_cm3": 0.0, "voxel_count": 0, "hu_mean": 0.0, "hu_std": 0.0}
            return self.mask

        # 4. Selezione cavita ventricolari escludendo il liquor corticale periferico
        selected_mask = np.zeros_like(cleaned, dtype=bool)
        total_voxels = 0

        z_len, y_len, x_len = self.volume.shape
        center_box = (
            slice(int(z_len * 0.15), int(z_len * 0.85)),
            slice(int(y_len * 0.20), int(y_len * 0.80)),
            slice(int(x_len * 0.20), int(x_len * 0.80))
        )

        for comp_id in range(1, num_features + 1):
            comp_mask = (labeled_array == comp_id)
            vox_count = int(np.count_nonzero(comp_mask))
            vol_cm3 = vox_count * self.voxel_volume_cm3

            if min_vol_cm3 <= vol_cm3 <= max_vol_cm3:
                if np.any(comp_mask[center_box]):
                    selected_mask |= comp_mask
                    total_voxels += vox_count

        self.mask = selected_mask
        if total_voxels > 0:
            hu_vals = self.volume[self.mask]
            self.metrics = {
                "ventricle_volume_cm3": round(total_voxels * self.voxel_volume_cm3, 3),
                "voxel_count": total_voxels,
                "hu_mean": round(float(np.mean(hu_vals)), 2),
                "hu_std": round(float(np.std(hu_vals)), 2)
            }
        else:
            self.metrics = {"ventricle_volume_cm3": 0.0, "voxel_count": 0, "hu_mean": 0.0, "hu_std": 0.0}

        return self.mask
