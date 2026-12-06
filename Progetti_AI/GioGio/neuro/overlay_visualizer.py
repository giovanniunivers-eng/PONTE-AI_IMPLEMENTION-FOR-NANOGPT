"""Overlay and multi-planar report visualization module."""
from __future__ import annotations
from pathlib import Path
from typing import Tuple
import numpy as np
from PIL import Image

class MPRVisualizer:
    @staticmethod
    def create_overlay_slice(
        base_slice_uint8: np.ndarray,
        mask_slice_bool: np.ndarray,
        color: Tuple[int, int, int] = (255, 60, 60),
        alpha: float = 0.45
    ) -> np.ndarray:
        if base_slice_uint8.shape != mask_slice_bool.shape:
            raise ValueError(f"Shape mismatch: slice {base_slice_uint8.shape} vs mask {mask_slice_bool.shape}")
        rgb = np.stack([base_slice_uint8] * 3, axis=-1).astype(np.float32)
        if np.any(mask_slice_bool):
            overlay_color = np.array(color, dtype=np.float32)
            rgb[mask_slice_bool] = (1.0 - alpha) * rgb[mask_slice_bool] + alpha * overlay_color
        return np.clip(rgb, 0, 255).astype(np.uint8)

    @classmethod
    def save_mpr_triptych(
        cls,
        axial: np.ndarray,
        coronal: np.ndarray,
        sagittal: np.ndarray,
        out_path: str | Path
    ) -> None:
        target_h = max(axial.shape[0], coronal.shape[0], sagittal.shape[0])
        def pad_to_height(img: np.ndarray, h: int) -> np.ndarray:
            diff = h - img.shape[0]
            if diff <= 0:
                return img
            pad_top = diff // 2
            pad_bottom = diff - pad_top
            if img.ndim == 2:
                return np.pad(img, ((pad_top, pad_bottom), (0, 0)), mode="constant", constant_values=0)
            return np.pad(img, ((pad_top, pad_bottom), (0, 0), (0, 0)), mode="constant", constant_values=0)
        ax_p = pad_to_height(axial, target_h)
        cor_p = pad_to_height(coronal, target_h)
        sag_p = pad_to_height(sagittal, target_h)
        triptych = np.hstack([ax_p, cor_p, sag_p])
        Image.fromarray(triptych).save(out_path)
