from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from scipy.signal import welch
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

class MultimodalElectrophysiologySuite:
    def __init__(self, out_dir="anteprime"):
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.rng = np.random.default_rng(2026)

    def run_all(self):
        fs = 1000.0
        t = np.arange(0, 5.0, 1.0/fs)
        emg = (1.0 + 0.55*np.sin(2*np.pi*6.4*t)) * self.rng.normal(0, 42, len(t)) + 18*np.sin(2*np.pi*6.4*t)
        freqs, psd = welch(emg, fs=fs, nperseg=1024)
        peak = freqs[(freqs>=3)&(freqs<=15)][np.argmax(psd[(freqs>=3)&(freqs<=15)])]
        
        fig, ax = plt.subplots(figsize=(10, 4), facecolor="#0b0d12")
        ax.set_facecolor("#111622"); ax.tick_params(colors="#c9d1d9")
        ax.plot(freqs[freqs<35], psd[freqs<35], color="#00e5ff", lw=1.8)
        ax.axvline(peak, color="#ff1744", linestyle="--", label=f"Picco Tremore: {peak:.2f} Hz")
        ax.set_title("EMG SPETTRALE TREMORE", color="white")
        fig.tight_layout()
        fig.savefig(self.out_dir / "emg_tremor_spectral_profile.png", facecolor="#0b0d12")
        plt.close(fig)
        
        hours = np.linspace(0, 48, 500)
        asleep = ((hours>=7)&(hours<=14.5)) | ((hours>=31)&(hours<=38.5))
        alpha = np.where(asleep, 18, 36) + self.rng.normal(0, 2, 500)
        
        fig, ax = plt.subplots(figsize=(10, 4), facecolor="#0b0d12")
        ax.set_facecolor("#111622"); ax.tick_params(colors="#c9d1d9")
        ax.plot(hours, alpha, color="#00e676", label="Alpha PDR 10.4Hz")
        ax.set_title("HOLTER EEG 48 ORE", color="white")
        fig.tight_layout()
        fig.savefig(self.out_dir / "eeg_48h_circadian_hypnogram.png", facecolor="#0b0d12")
        plt.close(fig)
        
        hr = np.where(asleep, 61, 76) + self.rng.normal(0, 3, 500)
        fig, ax = plt.subplots(figsize=(10, 4), facecolor="#0b0d12")
        ax.set_facecolor("#111622"); ax.tick_params(colors="#c9d1d9")
        ax.plot(hours, hr, color="#ff5252", label="FC Media")
        ax.set_title("HOLTER ECG HRV 48 ORE", color="white")
        fig.tight_layout()
        fig.savefig(self.out_dir / "ecg_hrv_autonomic_profile.png", facecolor="#0b0d12")
        plt.close(fig)

        return {"emg_peak": float(peak), "hr_mean": float(np.mean(hr))}
