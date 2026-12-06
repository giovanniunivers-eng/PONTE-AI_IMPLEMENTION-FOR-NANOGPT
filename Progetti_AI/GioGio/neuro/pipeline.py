"""End-to-end processing pipeline orchestrating loader, MPR, segmentation, and visualization."""
from __future__ import annotations
from pathlib import Path
from typing import Dict, Any, Tuple
import json
import numpy as np
from neuro.mpr_reconstructor import MPRReconstructor
from neuro.ventricle_segmenter import VentricleSegmenter
from neuro.overlay_visualizer import MPRVisualizer

class NeuroPipeline:
    def __init__(self, volume: np.ndarray, spacing: Tuple[float, float, float] = (0.625, 0.338, 0.338)):
        self.volume = volume
        self.spacing = spacing
        self.mpr = MPRReconstructor(volume, spacing=spacing)
        self.segmenter = VentricleSegmenter(volume, spacing=spacing)

    def run(self, output_dir: str | Path = "anteprime") -> Dict[str, Any]:
        out_p = Path(output_dir)
        out_p.mkdir(parents=True, exist_ok=True)
        mask = self.segmenter.segment()
        metrics = self.segmenter.metrics
        z_slices_sum = np.sum(mask, axis=(1, 2))
        best_z = int(np.argmax(z_slices_sum)) if np.max(z_slices_sum) > 0 else self.volume.shape[0] // 2
        best_y = self.volume.shape[1] // 2
        best_x = self.volume.shape[2] // 2
        ax_base = self.mpr.apply_preset(self.mpr.get_axial(best_z), "brain")
        cor_base = self.mpr.apply_preset(self.mpr.get_coronal(best_y), "brain")
        sag_base = self.mpr.apply_preset(self.mpr.get_sagittal(best_x), "brain")
        ax_mask = mask[best_z, :, :]
        mpr_mask = MPRReconstructor(mask.astype(np.int16), spacing=self.spacing)
        cor_mask = mpr_mask.get_coronal(best_y) > 0
        sag_mask = mpr_mask.get_sagittal(best_x) > 0
        ax_over = MPRVisualizer.create_overlay_slice(ax_base, ax_mask, color=(255, 50, 50))
        cor_over = MPRVisualizer.create_overlay_slice(cor_base, cor_mask, color=(50, 180, 255))
        sag_over = MPRVisualizer.create_overlay_slice(sag_base, sag_mask, color=(50, 255, 120))
        triptych_path = out_p / "mpr_ventricle_triptych.png"
        MPRVisualizer.save_mpr_triptych(ax_over, cor_over, sag_over, triptych_path)
        report = {
            "metrics": metrics,
            "selected_slices": {"axial_z": best_z, "coronal_y": best_y, "sagittal_x": best_x},
            "output_files": {"triptych": str(triptych_path)}
        }
        with open(out_p / "diagnostic_report.json", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        return report
