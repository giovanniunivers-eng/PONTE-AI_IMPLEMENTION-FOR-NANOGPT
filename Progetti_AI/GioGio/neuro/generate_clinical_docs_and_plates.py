from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(r"D:\Progetti_AI\GioGio")
ANTEPRIME = ROOT / "anteprime"
ANTEPRIME.mkdir(parents=True, exist_ok=True)


def render_plates():
    plt.style.use("dark_background")
    fig = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor="#000000")
    fig.suptitle(
        "HD-EEG 256-CHANNEL GEODESIC SENSOR NET & CORTICAL SOURCE LOCALIZATION (HOLTER 48H)",
        color="#00E5FF", fontsize=17, fontweight="bold", y=0.96
    )
    gs = fig.add_gridspec(2, 3, width_ratios=[1.1, 1.1, 1.2], hspace=0.28, wspace=0.22)

    ax1 = fig.add_subplot(gs[:, 0], facecolor="#000000")
    g = np.linspace(-1.15, 1.15, 220)
    xx, yy = np.meshgrid(g, g)
    rr = np.sqrt(xx**2 + yy**2)
    fld = np.ma.masked_where(
        rr > 1.0,
        1.85 * np.exp(-(xx**2 + (yy + 0.55)**2) / 0.16) - 0.55 * np.exp(-((xx + 0.32)**2 + (yy - 0.45)**2) / 0.14)
    )
    im = ax1.contourf(xx, yy, fld, levels=28, cmap="jet")
    th = np.linspace(0, 2 * np.pi, 300)
    ax1.plot(np.cos(th), np.sin(th), color="#FFFFFF", lw=2.2)
    ax1.plot([-0.12, 0.0, 0.12], [1.0, 1.14, 1.0], color="#FFFFFF", lw=2.2)
    pts = [
        (r * np.cos(2 * np.pi * k / max(6, int(round(2 * np.pi * r * 8.5)))),
         r * np.sin(2 * np.pi * k / max(6, int(round(2 * np.pi * r * 8.5)))))
        for r in np.linspace(0.08, 0.96, 9)
        for k in range(max(6, int(round(2 * np.pi * r * 8.5))))
    ][:256]
    pts = np.array(pts)
    ax1.scatter(pts[:, 0], pts[:, 1], s=14, c="#FFFFFF", edgecolors="#000000", lw=0.5, alpha=0.88)
    ax1.set_aspect("equal")
    ax1.axis("off")
    ax1.set_title("256-CH GEODESIC SCALP NET (PDR 10.4 Hz)", color="#00E5FF", fontsize=13, fontweight="bold")
    plt.colorbar(im, ax=ax1, fraction=0.046, pad=0.03).set_label("Spectral Power (uV^2/Hz)", color="#ECEFF1")

    ax2 = fig.add_subplot(gs[:, 1], projection="3d", facecolor="#000000")
    u, v = np.linspace(0, 2 * np.pi, 50), np.linspace(0, np.pi, 35)
    ax2.plot_wireframe(
        68 * np.outer(np.cos(u), np.sin(v)),
        84 * np.outer(np.sin(u), np.sin(v)),
        62 * np.outer(np.ones_like(u), np.cos(v)),
        color="#00B8D4", alpha=0.14, lw=0.6
    )
    dip = np.array([[-18, -68, 12], [18, -68, 12], [-28, 34, -6], [-16, 22, 22], [-24, -18, -14], [24, -18, -14]])
    ax2.scatter(dip[:2, 0], dip[:2, 1], dip[:2, 2], s=140, c="#00E676", label="Occipital Alpha (10.4 Hz)")
    ax2.scatter(dip[2:4, 0], dip[2:4, 1], dip[2:4, 2], s=160, c="#FF1744", label="Left Fronto-Callosal TAI-II")
    ax2.scatter(dip[4:, 0], dip[4:, 1], dip[4:, 2], s=130, c="#FFB300", label="Hippocampus (RAVLT 14/15)")
    ax2.xaxis.pane.fill = ax2.yaxis.pane.fill = ax2.zaxis.pane.fill = False
    ax2.view_init(elev=22, azim=-115)
    ax2.set_title("3D CORTICAL SOURCE LOCALIZATION (eLORETA)", color="#00E5FF", fontsize=13, fontweight="bold")
    ax2.legend(loc="lower center", facecolor="#0D1117", fontsize=9)

    ax3 = fig.add_subplot(gs[0, 2], facecolor="#000000")
    fr = np.linspace(0.5, 40, 350)
    ax3.plot(fr, 24 / (fr**0.85) + 18.5 * np.exp(-((fr - 10.4)**2) / 0.9), color="#00E676", lw=2.3, label="Occipital PDR = 10.4 Hz")
    ax3.plot(fr, 21 / (fr**0.85) + 4.8 * np.exp(-((fr - 18.5)**2) / 4.5), color="#00E5FF", lw=1.9, label="Frontal Left Beta")
    ax3.set_title("POWER SPECTRAL DENSITY (0 IED / 48H HOLTER)", color="#FFFFFF", fontsize=12)
    ax3.legend(facecolor="#0D1117", fontsize=9)
    ax3.grid(color="#1C2833", ls="--", lw=0.6)

    ax4 = fig.add_subplot(gs[1, 2], facecolor="#000000")
    th_s = np.linspace(0, 8, 320)
    hyp = np.where((th_s % 1.5) < 0.45, 3, np.where((th_s % 1.5) < 0.95, 2, np.where((th_s % 1.5) < 1.25, 1, 4)))
    ax4.step(th_s, hyp, color="#FFB300", lw=2.2, where="mid")
    ax4.set_yticks([1, 2, 3, 4])
    ax4.set_yticklabels(["N1", "N2", "N3 (Glymphatic)", "REM"])
    ax4.invert_yaxis()
    ax4.set_title("NOCTURNAL SLEEP & GLYMPHATIC N3 CYCLES", color="#FFFFFF", fontsize=12)
    ax4.grid(color="#1C2833", ls="--", lw=0.6)

    fig.subplots_adjust(left=0.03, right=0.97, top=0.90, bottom=0.07)
    fig.savefig(ANTEPRIME / "hd_eeg_256ch_topography.png", facecolor="#000000")
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(19.2, 10.8), dpi=100, facecolor="#000000")
    fig.suptitle(
        "BIOMECHANICAL SPINE & CSF CANAL ANALYSIS — POST-TRAUMA (30/04/2025) | LORDOSIS 14.2°",
        color="#00E5FF", fontsize=17, fontweight="bold", y=0.95
    )
    yc = np.linspace(0, 10, 100)
    axes[0].plot(-0.85 * np.sin(np.pi * yc / 10), yc, color="#546E7A", ls="--", lw=2, label="Physiological (~34°)")
    axes[0].plot(-0.32 * np.sin(np.pi * yc / 10), yc, color="#00E5FF", lw=3, label="Observed (14.2°)")
    for i, lbl in enumerate(["C1", "C2", "C3", "C4", "C5", "C6", "C7"]):
        y_i = 9.2 - i * 1.35
        x_i = -0.32 * np.sin(np.pi * y_i / 10)
        axes[0].scatter([x_i], [y_i], s=240, marker="s", color="#FF1744" if lbl in {"C4", "C5", "C6"} else "#00E676")
        axes[0].text(x_i + 0.14, y_i - 0.1, f"{lbl} {'(<=2.9mm)' if lbl in {'C4', 'C5', 'C6'} else ''}", color="#FFFFFF", fontweight="bold")
    axes[0].set_xlim(-1.4, 1.6)
    axes[0].set_title("CERVICAL ALIGNMENT & C4-C6", color="#FFFFFF")
    axes[0].legend(facecolor="#0D1117")
    axes[0].grid(color="#1C2833", ls=":")

    lv = ["L1-L2", "L2-L3", "L3-L4", "L4-L5", "L5-S1"]
    bg = [0.8, 1.1, 1.4, 3.4, 3.7]
    bars = axes[1].barh(lv, bg, color=["#00E676", "#00E676", "#FFB300", "#FF1744", "#FF1744"], height=0.5)
    for b, v in zip(bars, bg):
        axes[1].text(v + 0.1, b.get_y() + b.get_height() / 2, f"{v:.1f} mm", va="center", color="#FFF", fontweight="bold")
    axes[1].set_xlim(0, 5.5)
    axes[1].invert_yaxis()
    axes[1].set_title("LUMBOSACRAL DISCS (L4-S1 MAX 3.7 mm)", color="#FFFFFF")
    axes[1].grid(color="#1C2833", ls=":")

    axes[2].axis("off")
    axes[2].set_title("CORD INTEGRITY & NEUROPHYSIOLOGY", color="#00E5FF", fontweight="bold")
    for idx_t, (k, v) in enumerate([
        ("Trauma Indice:", "30 Aprile 2025 (accelerazione/decelerazione)"),
        ("Lordosi Cervicale:", "14.2° (rettilineizzazione antalgica)"),
        ("Protrusioni Cervicali:", "C4-C6 focali (max 2.9 mm)"),
        ("Protrusioni Lombari:", "L4-S1 (max 3.7 mm)"),
        ("Midollo Spinale:", "Segnale omogeneo — ASSENZA di mielopatia"),
        ("Canale Liquorale:", "Continuita cranio-spinale C1-S1 conservata"),
        ("ENG / EMG:", "VCM/VCS nella norma | Tremore posturale 6.8 Hz"),
    ]):
        axes[2].text(0.04, 0.88 - idx_t * 0.12, k, color="#00E5FF", fontsize=11, fontweight="bold", transform=axes[2].transAxes)
        axes[2].text(0.04, 0.835 - idx_t * 0.12, v, color="#ECEFF1", fontsize=10.5, transform=axes[2].transAxes)
    fig.subplots_adjust(left=0.04, right=0.97, top=0.89, bottom=0.08, wspace=0.22)
    fig.savefig(ANTEPRIME / "spine_biomechanics_14deg.png", facecolor="#000000")
    plt.close(fig)
    print("[OK] Tavole HD-EEG 256ch e Biomeccanica Rachide generate.")


if __name__ == "__main__":
    render_plates()
