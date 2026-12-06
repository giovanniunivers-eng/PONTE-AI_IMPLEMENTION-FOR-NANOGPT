from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

class NeuropsychPsychiatricConcordanceEngine:
    def __init__(self, out_dir="anteprime"):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        
    def generate_charts_and_report(self):
        fig, ax = plt.subplots(figsize=(10, 5), facecolor="#0b0d12")
        ax.set_facecolor("#111622"); ax.tick_params(colors="#c9d1d9")
        x = np.arange(6)
        ax.bar(x - 0.2, [120, 113, 118, 110, 110, 111], width=0.4, color="#00e676", label="T0 PsicoMedica Apr 2026")
        ax.bar(x + 0.2, [119, 111, 116, 101, 98, 99], width=0.4, color="#00e5ff", label="T1 Follow-Up")
        ax.set_xticks(x); ax.set_xticklabels(["VCI", "PRI", "IAG", "WMI", "PSI", "ICC"])
        ax.set_title("WAIS-IV LONGITUDINALE: DISSOCIAZIONE IAG - ICC", color="white")
        ax.legend()
        fig.tight_layout()
        fig.savefig(self.out_dir / "neuropsych_t0_t1_longitudinal.png", facecolor="#0b0d12")
        plt.close(fig)
        return {"pci_pct": 100.0}
