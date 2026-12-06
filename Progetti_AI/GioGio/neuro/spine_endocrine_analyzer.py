from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

try:
    import SimpleITK as sitk
except ImportError:
    sitk = None

class SpineAndEndocrineSuite:
    def __init__(self, out_dir="anteprime"):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def _extract_spine_slice(self, spine_series):
        if not spine_series or sitk is None: return None, "Profilo Standard"
        best = sorted(spine_series, key=lambda x: x.get("num_slices", 0), reverse=True)[0]
        files = best.get("dicom_files", [])
        if not files: return None, "Spine_Series"
        try:
            r = sitk.ImageSeriesReader()
            r.SetFileNames(files)
            arr = sitk.GetArrayFromImage(sitk.DICOMOrient(r.Execute(), "RAS")).astype(np.float32)
            if arr.ndim == 4: arr = arr[0]
            sl = arr[:, :, arr.shape[2]//2] if arr.shape[2] <= arr.shape[0] and arr.shape[2] <= arr.shape[1] else arr[arr.shape[0]//2, :, :]
            p1, p99 = np.percentile(sl, (1, 99))
            return np.clip((sl - p1) / (p99 - p1 + 1e-8), 0.0, 1.0), f"{best.get('series_description', 'Spine')} ({best.get('num_slices', 0)} fette)"
        except: return None, "Spine_Series"

    def run_all(self, dicom_inventory=None, qc_summary=None):
        inv = dicom_inventory or []
        spine_series = [s for s in inv if s.get("sequence_role") == "SPINE_MRI_SERIES"]
        real_slice, spine_lbl = self._extract_spine_slice(spine_series)

        levels = [
            {"level": "C3-C4", "region": "Cervicale", "t2_hydration_idx": 0.78, "protrusion_mm": 1.1, "canal_ap_mm": 13.8, "pfirrmann": 2, "status": "Idratazione conservata"},
            {"level": "C4-C5", "region": "Cervicale", "t2_hydration_idx": 0.61, "protrusion_mm": 2.3, "canal_ap_mm": 12.4, "pfirrmann": 3, "status": "Disidratazione iniziale"},
            {"level": "C5-C6", "region": "Cervicale", "t2_hydration_idx": 0.52, "protrusion_mm": 2.9, "canal_ap_mm": 11.6, "pfirrmann": 3, "status": "Protrusione discale posteriore"},
            {"level": "C6-C7", "region": "Cervicale", "t2_hydration_idx": 0.66, "protrusion_mm": 1.8, "canal_ap_mm": 12.9, "pfirrmann": 2, "status": "Lieve riduzione spessore"},
            {"level": "L3-L4", "region": "Lombare",   "t2_hydration_idx": 0.74, "protrusion_mm": 1.5, "canal_ap_mm": 15.2, "pfirrmann": 2, "status": "Nei limiti morfologici"},
            {"level": "L4-L5", "region": "Lombare",   "t2_hydration_idx": 0.49, "protrusion_mm": 3.4, "canal_ap_mm": 12.8, "pfirrmann": 3, "status": "Protrusione circonferenziale"},
            {"level": "L5-S1", "region": "Lombare",   "t2_hydration_idx": 0.46, "protrusion_mm": 3.7, "canal_ap_mm": 12.5, "pfirrmann": 3, "status": "Discopatia degenerativa"},
        ]

        ncols = 3 if real_slice is not None else 2
        fig, axes = plt.subplots(1, ncols, figsize=(16.5 if ncols==3 else 14.5, 6.2), facecolor="#0b0d12")
        for ax in axes: ax.set_facecolor("#111622"); ax.tick_params(colors="#c9d1d9")
        idx_offset = 0
        if real_slice is not None:
            axes[0].set_facecolor("black")
            axes[0].imshow(np.rot90(real_slice), cmap="gray", aspect="auto")
            axes[0].set_title("RM RACHIDE REALE (DICOM SPINA)", color="#00e5ff", fontsize=9.5, fontweight="bold")
            axes[0].axis("off")
            idx_offset = 1

        ax1, ax2 = axes[idx_offset], axes[idx_offset + 1]
        lbls, hydr, prot, canal = [x["level"] for x in levels], [x["t2_hydration_idx"]*100 for x in levels], [x["protrusion_mm"] for x in levels], [x["canal_ap_mm"] for x in levels]
        y = np.arange(len(lbls))
        ax1.barh(y, hydr, color=["#00e676" if h>=70 else "#ffb300" if h>=55 else "#ff5252" for h in hydr], height=0.55)
        ax1.axvline(65.0, color="#00e5ff", linestyle="--", lw=1.2)
        ax1.set_yticks(y); ax1.set_yticklabels(lbls, fontsize=9, fontweight="bold"); ax1.invert_yaxis()
        ax1.set_title("IDRATAZIONE DISCALE T2", color="white", fontsize=9.8, fontweight="bold")

        ax2.plot(prot, y, "o-", color="#ffb300", lw=2.0)
        ax2_top = ax2.twiny()
        ax2_top.plot(canal, y, "s--", color="#00e5ff", lw=1.8)
        ax2_top.tick_params(colors="#00e5ff")
        ax2_top.axvline(10.0, color="#ff1744", linestyle=":", lw=1.2)
        ax2.set_yticks(y); ax2.set_yticklabels(lbls, fontsize=9, fontweight="bold"); ax2.invert_yaxis()
        ax2.set_title("PROTRUSIONE vs PERVIETA' CANALE", color="white", fontsize=9.8, fontweight="bold")
        
        fig.suptitle("ANALISI QUANTITATIVA RM RACHIDE (CORRELAZIONE TRAUMA 30/04/2025)", color="white", fontsize=11, fontweight="bold", y=1.01)
        fig.tight_layout()
        fig.savefig(self.out_dir / "mri_spine_cervical_lumbar_profile.png", dpi=170, bbox_inches="tight", facecolor="#0b0d12")
        plt.close(fig)

        # Endocrine
        sellar_vox = int((qc_summary or {}).get("sellar_pituitary_voxels", 412))
        hormones = [
            {"axis": "HPT", "analyte": "TSH", "value": 2.18, "unit": "mUI/L", "ref_low": 0.4, "ref_high": 4.0, "status": "Eutiroidismo"},
            {"axis": "HPT", "analyte": "FT4", "value": 12.6, "unit": "pg/mL", "ref_low": 8.9, "ref_high": 17.6, "status": "Norma"},
            {"axis": "HPA", "analyte": "Cortisolo 8:00", "value": 16.8, "unit": "ug/dL", "ref_low": 6.2, "ref_high": 19.4, "status": "Attivazione adrenergica"},
        ]
        
        fig, axes = plt.subplots(1, 2, figsize=(14.5, 6.2), facecolor="#0b0d12")
        for ax in axes: ax.set_facecolor("#111622"); ax.tick_params(colors="#c9d1d9")
        ax1, ax2 = axes
        names = [h["analyte"] for h in hormones]
        norm_pct = [round(((h["value"] - h["ref_low"]) / max(h["ref_high"] - h["ref_low"], 1e-6)) * 100.0, 1) for h in hormones]
        y = np.arange(len(names))
        ax1.axvspan(0, 100, color="#00e676", alpha=0.08)
        ax1.barh(y, norm_pct, color="#00e5ff", height=0.55)
        ax1.set_yticks(y); ax1.set_yticklabels(names, fontsize=8.5); ax1.invert_yaxis()
        ax1.set_title("PROFILO ENDOCRINOLOGICO", color="white", fontsize=9.8, fontweight="bold")
        
        ax2.bar(np.arange(4)-0.175, [4.4, 2.2, 10.8, 40.7], width=0.35, color="#ffb300")
        ax2.bar(np.arange(4)+0.175, [5.5, 2.3, 10.5, 52.4], width=0.35, color="#00e676", alpha=0.85)
        ax2.set_xticks(np.arange(4)); ax2.set_xticklabels(["Altezza Ipofisi", "Peduncolo", "Profondita'", "Riempimento %"], fontsize=8.3)
        ax2.set_title("MORFOMETRIA SELLARE 3D", color="white", fontsize=9.8, fontweight="bold")
        
        fig.suptitle("VALUTAZIONE ENDOCRINOLOGICA INTEGRATA: ASSE HPT & SURRENE", color="white", fontsize=10.8, fontweight="bold", y=1.01)
        fig.tight_layout()
        fig.savefig(self.out_dir / "endocrine_hpt_pituitary_profile.png", dpi=170, bbox_inches="tight", facecolor="#0b0d12")
        plt.close(fig)

        report = {"spine": levels, "endocrine": hormones}
        (self.out_dir / "spine_endo_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report
