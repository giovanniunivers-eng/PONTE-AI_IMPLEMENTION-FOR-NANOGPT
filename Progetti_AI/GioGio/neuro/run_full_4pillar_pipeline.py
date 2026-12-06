from __future__ import annotations
import sys
import traceback
from neuro.torchio_monai_loader import TorchIOMonaiLoader
from neuro.spine_endocrine_analyzer import SpineAndEndocrineSuite
from neuro.electrophysiology_multimodal import MultimodalElectrophysiologySuite
from neuro.neuropsych_longitudinal_engine import NeuropsychPsychiatricConcordanceEngine
from neuro.web_dashboard_builder import WebDashboardBuilder
from neuro.github_dossier_generator import GitHubDossierGenerator

def run_all():
    print("[RUNNER] Avvio Pipeline Integrata su DICOM reali (Encefalo + Spina)...")
    try:
        p1 = TorchIOMonaiLoader().run_stage1_pipeline()
        print(f"[OK] Pilastro 1 (N4 1mm): {p1['qc']['source']} | {p1['qc']['total_dicom_series_found']} Serie Rilevate.")
        
        se = SpineAndEndocrineSuite().run_all(dicom_inventory=p1['inventory'], qc_summary=p1['qc'])
        print("[OK] Rachide & Endocrinologia generati.")
        
        ep = MultimodalElectrophysiologySuite().run_all()
        print(f"[OK] Elettrofisiologia (EMG {ep['emg_peak']:.1f}Hz, ECG HR {ep['hr_mean']:.1f}bpm) generati.")
        
        npsy = NeuropsychPsychiatricConcordanceEngine().generate_charts_and_report()
        print(f"[OK] Neuropsicologia Longitudinale (PCI {npsy['pci_pct']}%) generata.")
        
        WebDashboardBuilder().build_dashboard(qc_summary=p1['qc'])
        GitHubDossierGenerator().generate()
        print("[OK] Web Dashboard e Dossier GitHub completati con successo!")
        print("\n>>> PIPELINE COMPLETATA. APRI 'DOSSIER_CLINICO_INTEGRATO.md' O 'anteprime/index.html' <<<")
    except Exception as e:
        print(f"[ERRORE FATALE PIPELINE] {e}")
        traceback.print_exc()

if __name__ == "__main__":
    run_all()
