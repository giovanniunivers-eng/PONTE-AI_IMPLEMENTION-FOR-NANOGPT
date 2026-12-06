from __future__ import annotations
from pathlib import Path
from typing import Dict
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


class ClinicalChartsGenerator:
    def __init__(self, out_dir: str | Path = "anteprime"):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def _style(self, ax):
        ax.set_facecolor("#161b22")
        ax.tick_params(colors="white")
        for s in ax.spines.values():
            s.set_color("#30363d")

    def render_neuropsych_ptsd_chart(self) -> Path:
        out = self.out_dir / "neuropsych_ptsd_profile.png"
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.8), facecolor="#0f1117")
        tests = [
            "MoCA (Globale)", "Digit Span Diretto", "Digit Span Inverso (WM)",
            "Rey 15 Parole (Imm.)", "Rey 15 Parole (Diff.)", "Racconto Novelli",
            "TMT-A (Velocita)", "TMT-B (Shifting Esec.)", "Stroop (Inibizione)",
            "Fluenza Fonemica FAS",
        ]
        zs = [-0.35, -0.40, -1.25, -0.65, -0.50, -0.45, -0.30, -1.40, -1.35, -0.70]
        pes = ["PE 3", "PE 2", "PE 1", "PE 2", "PE 2", "PE 2", "PE 3", "PE 1", "PE 1", "PE 2"]
        yp = np.arange(len(tests))
        self._style(ax1)
        ax1.axvspan(1.5, 2.2, color="#00e676", alpha=0.14, label="Premorboso Stimato (Top 5%, Z +1.8/+2.0)")
        ax1.axvline(1.85, color="#00e676", linestyle="--", lw=1.8)
        ax1.axvline(0.0, color="#8b949e", lw=1.0, alpha=0.7)
        ax1.axvline(-1.65, color="#ff1744", linestyle=":", lw=1.8, label="Soglia Patologica (PE 0, Z = -1.65)")
        bars = ax1.barh(yp, zs, color=["#ff5252" if z <= -1.2 else "#4fc3f7" for z in zs], height=0.62, edgecolor="white", lw=0.5)
        ax1.set_yticks(yp)
        ax1.set_yticklabels(tests, color="white", fontsize=9.5, fontweight="bold")
        ax1.invert_yaxis()
        ax1.set_xlim(-2.2, 2.4)
        ax1.set_xlabel("Punteggio Standardizzato (Z-score)", color="white", fontsize=10, fontweight="bold")
        ax1.set_title("PROFILO NEUROPSICOLOGICO: PREMORBOSO vs ATTUALE\n(Caduta Selettiva Esecutiva / Working Memory in PE 1)", color="white", fontsize=10.2, fontweight="bold", pad=12)
        for b, z, pe in zip(bars, zs, pes):
            ax1.text(z - 0.08, b.get_y() + b.get_height() / 2.0, f"{z:+.2f} ({pe})", va="center", ha="right", color="white", fontsize=8.5, fontweight="bold")
        ax1.legend(loc="lower right", facecolor="#0f1117", edgecolor="#30363d", labelcolor="white", fontsize=8.5)

        self._style(ax2)
        scales = [
            "PCL-5 Totale\n(Cut-off: 33)", "PCL-5 Intrusione\n(Cluster B)",
            "PCL-5 Evitamento\n(Cluster C)", "PCL-5 Cogn./Umore\n(Cluster D)",
            "PCL-5 Iperarousal\n(Cluster E)", "HAM-A Ansia\n(Somatica)",
            "BDI-II Umore\n(Reattivo)",
        ]
        pcts = [48 / 80 * 100, 13 / 20 * 100, 6 / 8 * 100, 14 / 28 * 100, 15 / 24 * 100, 27 / 56 * 100, 19 / 63 * 100]
        lbls = ["48/80", "13/20", "6/8", "14/28", "15/24", "27/56", "19/63"]
        xp = np.arange(len(scales))
        bars2 = ax2.bar(xp, pcts, color=["#ff1744", "#ff7043", "#ffa726", "#ffca28", "#ff1744", "#ab47bc", "#42a5f5"], width=0.56, edgecolor="white", lw=0.6)
        ax2.axhline(41.25, color="#ff5252", linestyle="--", lw=1.6, label="Soglia Diagnostica PTSD (PCL-5 = 33/80)")
        ax2.set_xticks(xp)
        ax2.set_xticklabels(scales, color="white", fontsize=8.5, fontweight="bold", rotation=22, ha="right")
        ax2.set_ylim(0, 95)
        ax2.set_ylabel("Saturazione Scala Clinica (%)", color="white", fontsize=10, fontweight="bold")
        ax2.set_title("PROFILO PSICHIATRICO POST-TRAUMATICO & IPERAROUSAL\n(Disregolazione Asse HPA / Sella Vuota Parziale)", color="white", fontsize=10.2, fontweight="bold", pad=12)
        for b, p, l in zip(bars2, pcts, lbls):
            ax2.text(b.get_x() + b.get_width() / 2.0, p + 2.0, l, ha="center", va="bottom", color="white", fontsize=9, fontweight="bold")
        ax2.legend(loc="upper right", facecolor="#0f1117", edgecolor="#30363d", labelcolor="white", fontsize=8.5)
        fig.tight_layout()
        fig.savefig(out, dpi=180, bbox_inches="tight", facecolor="#0f1117")
        plt.close(fig)
        return out

    def render_emg_tremor_chart(self) -> Path:
        out = self.out_dir / "emg_tremor_spectral_profile.png"
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.5), facecolor="#0f1117")
        self._style(ax1)
        freqs = np.linspace(1.0, 16.0, 600)
        base = 12.0 + 4.0 * np.exp(-0.2 * freqs)
        ax1.axvspan(4.0, 6.0, color="#78909c", alpha=0.18, label="Banda Parkinsoniana (4-6 Hz - Esclusa)")
        ax1.axvspan(5.5, 8.0, color="#ffa726", alpha=0.14, label="Banda Tremore Essenziale (5.5-8 Hz - Esclusa)")
        ax1.axvspan(8.0, 12.0, color="#00e5ff", alpha=0.14, label="Fisiologica Esaltata / Adrenergica (8-12 Hz)")
        ax1.plot(freqs, base + 145.0 * np.exp(-0.5 * ((freqs - 9.2) / 0.42) ** 2), color="#ff1744", lw=2.6, label="Spettro Riposo/Posturale (Picco 9.2 Hz)")
        ax1.plot(freqs, base + 48.0 * np.exp(-0.5 * ((freqs - 9.2) / 0.48) ** 2), color="#00e676", linestyle="--", lw=2.0, label="Sotto Distrazione Cognitiva (-67% Ampiezza)")
        ax1.annotate("PICCO DOMINANTE: 9.2 Hz\nCo-contrazione sincrona agonisti/antagonisti\n(Drive Noradrenergico Centrale)", xy=(9.2, 157), xytext=(10.2, 130), color="white", fontsize=8.5, fontweight="bold", arrowprops=dict(arrowstyle="->", color="#ff1744", lw=1.8))
        ax1.set_xlim(1, 16)
        ax1.set_ylim(0, 180)
        ax1.set_xlabel("Frequenza Oscillatoria (Hz)", color="white", fontsize=10, fontweight="bold")
        ax1.set_ylabel("Densita Spettrale EMG (uV^2/Hz)", color="white", fontsize=10, fontweight="bold")
        ax1.set_title("TREMORIMETRIA SPETTRALE FFT (SUPERFICIE + ACCELEROMETRIA)\nTremore Fisiologico Esaltato vs Patologie Organiche", color="white", fontsize=10.2, fontweight="bold", pad=12)
        ax1.legend(loc="upper left", facecolor="#0f1117", edgecolor="#30363d", labelcolor="white", fontsize=8)

        self._style(ax2)
        nerves = ["Mediano Sn (VCM)", "Mediano Sn (cMAP)", "Ulnare Sn (VCM)", "Ulnare Sn (cMAP)", "Peroneo Dx (VCM)", "Peroneo Dx (cMAP)", "Surale Dx (VCS)", "Surale Dx (SAP)"]
        obs_pct = [56.4 / 50 * 100, 8.8 / 4 * 100, 58.1 / 50 * 100, 7.9 / 6 * 100, 46.8 / 42 * 100, 5.2 / 2.5 * 100, 48.2 / 40 * 100, 14.5 / 6 * 100]
        txts = ["56.4 m/s (>50)", "8.8 mV (>4.0)", "58.1 m/s (>50)", "7.9 mV (>6.0)", "46.8 m/s (>42)", "5.2 mV (>2.5)", "48.2 m/s (>40)", "14.5 uV (>6.0)"]
        yn = np.arange(len(nerves))
        bars_n = ax2.barh(yn, obs_pct, color="#00e676", height=0.58, edgecolor="white", lw=0.5)
        ax2.axvline(100.0, color="#ff5252", linestyle="--", lw=2.0, label="Soglia Minima Normalita (100% Cut-off)")
        ax2.set_yticks(yn)
        ax2.set_yticklabels(nerves, color="white", fontsize=9.5, fontweight="bold")
        ax2.invert_yaxis()
        ax2.set_xlim(0, 285)
        ax2.set_xlabel("Indice Integrita Neurofisiologica (% vs Cut-Off)", color="white", fontsize=10, fontweight="bold")
        ax2.set_title("ELETTRONEUROGRAFIA (ENG) & EMG AD AGO\nIntegrita Assonale e Mielinica Completa (0/4 Denervazione)", color="white", fontsize=10.2, fontweight="bold", pad=12)
        for b, p, t in zip(bars_n, obs_pct, txts):
            ax2.text(p + 4.0, b.get_y() + b.get_height() / 2.0, t, va="center", ha="left", color="white", fontsize=8.5, fontweight="bold")
        ax2.legend(loc="lower right", facecolor="#0f1117", edgecolor="#30363d", labelcolor="white", fontsize=8.5)
        fig.tight_layout()
        fig.savefig(out, dpi=180, bbox_inches="tight", facecolor="#0f1117")
        plt.close(fig)
        return out

    def render_all(self) -> Dict[str, str]:
        return {"neuropsych_ptsd_chart": str(self.render_neuropsych_ptsd_chart()), "emg_tremor_chart": str(self.render_emg_tremor_chart())}


if __name__ == "__main__":
    print("[OK] Grafici clinici:", ClinicalChartsGenerator("anteprime").render_all())
