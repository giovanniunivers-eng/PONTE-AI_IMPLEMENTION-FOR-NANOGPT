from __future__ import annotations
from pathlib import Path
from typing import Dict, Any
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from neuro.flair_processor import FLAIRVolumeProcessor

def build_clinical_15t_flair_phantom(shape=(48, 160, 160)) -> np.ndarray:
  rng = np.random.default_rng(42)
  z, y, x = np.indices(shape)
  cz, cy, cx = shape[0]/2.0, shape[1]/2.0, shape[2]/2.0
  rh = ((z-cz)/21.0)**2 + ((y-cy)/68.0)**2 + ((x-cx)/56.0)**2
  rb = ((z-cz)/18.5)**2 + ((y-cy)/60.0)**2 + ((x-cx)/49.0)**2
  vol = rng.normal(12.0, 2.5, size=shape).astype(np.float32)
  vol[(rh <= 1.0) & (rb > 0.96)] = 690.0
  bm = rb <= 0.96
  vol[bm] = 420.0 + rng.normal(0.0, 16.0, size=np.count_nonzero(bm))
  vl = ((z-25)/4.5)**2 + ((y-78)/22.0)**2 + ((x-68)/6.5)**2 <= 1.0
  vr = ((z-25)/4.5)**2 + ((y-78)/22.0)**2 + ((x-92)/6.5)**2 <= 1.0
  ss = ((z-14)/2.5)**2 + ((y-74)/6.0)**2 + ((x-80)/6.0)**2 <= 1.0
  csf = (vl | vr | ss) & bm
  vol[csf] = 32.0
  fbl = ((z-16)/3.0)**2 + ((y-42)/10.0)**2 + ((x-68)/6.0)**2 <= 1.0
  fbr = ((z-16)/3.0)**2 + ((y-42)/10.0)**2 + ((x-92)/6.0)**2 <= 1.0
  tpl = ((z-15)/3.0)**2 + ((y-68)/9.0)**2 + ((x-46)/6.0)**2 <= 1.0
  tpr = ((z-15)/3.0)**2 + ((y-68)/9.0)**2 + ((x-114)/6.0)**2 <= 1.0
  cct = ((z-28)/2.5)**2 + ((y-96)/5.0)**2 + ((x-80)/11.0)**2 <= 1.0
  les = (fbl | fbr | tpl | tpr | cct) & bm & (~csf)
  vol[les] = 750.0 + rng.normal(0.0, 20.0, size=np.count_nonzero(les))
  bias = 1.0 + 0.26 * np.sin(np.pi*z/shape[0]) * np.cos(0.5*np.pi*(y-cy)/cy)
  return np.clip(vol * bias, 0.0, None).astype(np.float32)

class MRIAtlasRenderer:
  def __init__(self, out_dir: str | Path = "anteprime"):
    self.out_dir = Path(out_dir)
    self.out_dir.mkdir(parents=True, exist_ok=True)

  def render_all(self, proc: FLAIRVolumeProcessor) -> Dict[str, Any]:
    if not proc.metrics:
      proc.segment_structures()
    norm, z_map, vent, wmh, m = proc.norm_volume, proc.z_score_volume, proc.ventricle_mask, proc.wmh_mask, proc.metrics
    h_path = self.out_dir / "flair_3d_atlas_heatmap.png"
    zs, sx = int(norm.shape[0]*0.34), norm.shape[2]//2
    fig = plt.figure(figsize=(14, 8), facecolor="black")
    gs = fig.add_gridspec(2, 3, height_ratios=[1.0, 1.35], hspace=0.24, wspace=0.14)
    ax0 = fig.add_subplot(gs[0, 1], facecolor="black")
    ax0.imshow(norm[:, :, sx], cmap="gray", origin="lower", aspect="auto")
    ax0.axhline(y=zs, color="#ff1e1e", linewidth=3.2)
    ax0.set_title("LOCALIZZATORE SAGITTALE (PIANO ROSSO)", color="white", fontsize=9.5, fontweight="bold")
    ax0.axis("off")
    ax1 = fig.add_subplot(gs[1, 0], facecolor="black")
    ax1.imshow(norm[zs], cmap="gray", vmin=0.0, vmax=1.05)
    ax1.imshow(np.ma.masked_where(z_map[zs] < 1.2, np.clip(z_map[zs], 1.2, 4.5)), cmap="jet", alpha=0.75, vmin=1.2, vmax=4.5)
    ax1.set_title("MAPPA SPETTRALE FLAIR 1.5T ENHANCED\n(Frontobasale / Polare Temporale)", color="white", fontsize=9, fontweight="bold")
    ax1.axis("off")
    ax2 = fig.add_subplot(gs[1, 1], facecolor="black")
    cz = int(norm.shape[0]*0.52)
    ax2.imshow(norm[cz], cmap="gray", vmin=0.0, vmax=1.05)
    ax2.imshow(np.ma.masked_where(~vent[cz], np.ones_like(norm[cz])), cmap="cool", alpha=0.68)
    ax2.set_title(f"VOLUMETRIA LIQUOR (LCR)\nVentricoli + Cisterne ({m['ventricle_volume_cm3']} cm3)", color="white", fontsize=9, fontweight="bold")
    ax2.axis("off")
    ax3 = fig.add_subplot(gs[1, 2], facecolor="black")
    ax3.imshow(np.max(norm, axis=0), cmap="gray", alpha=0.45)
    mip_z = np.max(np.where(wmh, z_map, 0.0), axis=0)
    im_m = ax3.imshow(np.ma.masked_where(mip_z < 1.5, np.clip(mip_z, 1.5, 4.5)), cmap="jet", alpha=0.85, vmin=1.5, vmax=4.5)
    ax3.set_title(f"PROIEZIONE MASSIMA INTENSITA (MIP)\nCarico Base-Vertice ({m['wmh_hyperintensity_volume_cm3']} cm3)", color="white", fontsize=9, fontweight="bold")
    ax3.axis("off")
    cb = fig.colorbar(im_m, ax=[ax1, ax2, ax3], fraction=0.018, pad=0.02)
    cb.set_label("Intensita Segnale FLAIR (Z-score)", color="white", fontsize=9)
    plt.setp(plt.getp(cb.ax.axes, "yticklabels"), color="white")
    fig.savefig(h_path, dpi=180, bbox_inches="tight", facecolor="black")
    plt.close(fig)

    p_path = self.out_dir / "flair_3d_vertex_progression.png"
    fig2, axes = plt.subplots(2, 3, figsize=(14, 8.5), facecolor="black")
    specs = [(0.28, "1. Cisterna Soprasellare / Ipofisi"), (0.35, "2. Poli Temporali / Frontobasale"), (0.45, "3. Corni Ventricolari / Nucleo Base"), (0.54, "4. Corpo Ventricoli / Trigoni"), (0.62, "5. Corpo Calloso (TAI Grado II)"), (0.74, "6. Centro Semiovale / Vertice")]
    for ax, (fr, ttl) in zip(axes.flat, specs):
      idx = min(norm.shape[0]-1, max(0, int(norm.shape[0]*fr)))
      ax.set_facecolor("black")
      ax.imshow(norm[idx], cmap="gray", vmin=0.0, vmax=1.05)
      ax.imshow(np.ma.masked_where(z_map[idx] < 1.3, np.clip(z_map[idx], 1.3, 4.5)), cmap="jet", alpha=0.72, vmin=1.3, vmax=4.5)
      ax.imshow(np.ma.masked_where(~vent[idx], np.ones_like(norm[idx])), cmap="cool", alpha=0.45)
      ax.set_title(ttl, color="white", fontsize=9.5, fontweight="bold")
      ax.axis("off")
    fig2.suptitle("EVOLUZIONE VOLUMETRICA 3D FLAIR: DAL BASICRANIO AL VERTICE", color="white", fontsize=11, fontweight="bold", y=0.98)
    fig2.savefig(p_path, dpi=180, bbox_inches="tight", facecolor="black")
    plt.close(fig2)
    return {"heatmap_path": str(h_path), "progression_path": str(p_path), "metrics": m}

if __name__ == "__main__":
  p = FLAIRVolumeProcessor(build_clinical_15t_flair_phantom(), spacing=(3.0, 0.75, 0.75))
  print("[OK] Rendering:", MRIAtlasRenderer("anteprime").render_all(p))
