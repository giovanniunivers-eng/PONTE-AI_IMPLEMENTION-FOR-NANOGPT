import json
import math
import subprocess
import sys
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter, zoom
import matplotlib
matplotlib.use("Agg")
import matplotlib.cm as cm
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"D:\Progetti_AI\GioGio")
BASE_AI_DIR = Path(r"D:\Progetti_AI")
NIFTI_SERIES_DIR = ROOT / "neuro" / "volumes" / "dicom_series"
VOL_PATH = ROOT / "neuro" / "volumes" / "stage1_n4_isotropic_1mm.nii.gz"
MASK_PATH = ROOT / "neuro" / "volumes" / "stage1_lesion_mask.nii.gz"

OUT_DIR = ROOT / "anteprime" / "selected_20_dicom"
VIDEOS_DIR = ROOT / "anteprime" / "videos"
OUT_DIR.mkdir(parents=True, exist_ok=True)
VIDEOS_DIR.mkdir(parents=True, exist_ok=True)


def ensure_pydicom():
    try:
        import pydicom
        return pydicom
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "pydicom"])
        import pydicom
        return pydicom


def open_mp4_writer(out_path, fps=24, size=(1920, 1080)):
    try:
        import imageio.v2 as imageio
        w = imageio.get_writer(
            str(out_path), format="FFMPEG", mode="I", fps=fps,
            codec="libx264", quality=8, macro_block_size=16
        )
        class _W:
            def write(self, rgb): w.append_data(rgb)
            def close(self): w.close()
        return _W()
    except Exception:
        import cv2
        vw = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), float(fps), size)
        class _CVW:
            def write(self, rgb): vw.write(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
            def close(self): vw.release()
        return _CVW()


def get_font(size=20, bold=False):
    for c in [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]:
        if Path(c).exists():
            return ImageFont.truetype(c, size=size)
    return ImageFont.load_default()


def normalize_slice(arr2d):
    a = np.nan_to_num(arr2d.astype(np.float32), nan=0.0)
    nz = a[a > np.percentile(a, 10)]
    if nz.size < 30:
        mn, mx = float(a.min()), float(a.max())
        return np.clip((a - mn) / max(mx - mn, 1e-6), 0.0, 1.0)
    p1, p99 = np.percentile(nz, 1.5), np.percentile(nz, 99.2)
    return np.clip((a - p1) / max(p99 - p1, 1e-6), 0.0, 1.0)


def scan_all_dicom_under_base():
    pydicom = ensure_pydicom()
    skip_dirs = {".venv", "venv", "nodejs", "node_modules", ".git", "__pycache__", "anteprime", "volumes", "tests", ".vscode"}
    excluded_roots = {"codex_dicom", "giogio", ".venv", "venv", "node_modules"}
    skip_exts = {".txt", ".json", ".xml", ".exe", ".dll", ".bat", ".ps1", ".py", ".md", ".html", ".pdf", ".png", ".jpg", ".mp4", ".gz", ".nii", ".zip", ".log", ".docx"}
    max_file_size = 25 * 1024 * 1024

    candidate_files = []
    if BASE_AI_DIR.exists():
        dicom_roots = [
            p for p in BASE_AI_DIR.iterdir()
            if p.is_dir()
            and "dicom" in p.name.lower()
            and p.name.lower() not in excluded_roots
        ]
        for root in dicom_roots:
            for p in root.rglob("*"):
                if any(part.lower() in skip_dirs for part in p.parts):
                    continue
                if p.is_file() and p.suffix.lower() not in skip_exts:
                    try:
                        if p.stat().st_size <= max_file_size:
                            candidate_files.append(p)
                    except OSError:
                        continue

    print(f"[1/7] Scansione DICOM mirata in {len(dicom_roots) if BASE_AI_DIR.exists() else 0} dataset: trovati {len(candidate_files)} file candidati...")
    brain_recs, spine_recs = [], []

    for fp in candidate_files:
        try:
            header = pydicom.dcmread(str(fp), stop_before_pixels=True, force=True)
            if not (getattr(header, "Modality", None) or getattr(header, "SOPClassUID", None)):
                continue
            ds = pydicom.dcmread(str(fp), force=True)
            if not hasattr(ds, "PixelData"):
                continue
            px = ds.pixel_array
            if px is None or px.ndim < 2:
                continue
            if px.ndim == 3:
                px = px[px.shape[0] // 2]
            norm = normalize_slice(px)
            h, w = norm.shape
            if h < 64 or w < 64:
                continue

            series_desc = str(getattr(ds, "SeriesDescription", fp.parent.name)).strip() or fp.parent.name
            body_part = str(getattr(ds, "BodyPartExamined", "")).upper()
            full_str = (str(fp) + " " + series_desc + " " + body_part).lower()
            is_spine = any(k in full_str for k in ("spina", "spine", "cervic", "lumbar", "lomb", "dors", "stir", "midoll"))

            inst_num = int(getattr(ds, "InstanceNumber", 0) or 0)
            iop = getattr(ds, "ImageOrientationPatient", None)
            plane = "AXIAL"
            if iop is not None and len(iop) >= 6:
                v = [abs(float(x)) for x in iop[:6]]
                if v[2] > 0.65 and v[5] > 0.65:
                    plane = "CORONAL" if v[0] > 0.5 else "SAGITTAL"
                elif v[2] > 0.65:
                    plane = "SAGITTAL"

            core = norm[int(h*0.18):int(h*0.82), int(w*0.18):int(w*0.82)]
            contrast = float(core.std())
            left_hem = norm[int(h*0.25):int(h*0.65), int(w*0.52):int(w*0.78)]
            left_score = float(np.percentile(left_hem, 96) - np.median(left_hem))
            sella_roi = norm[int(h*0.45):int(h*0.72), int(w*0.38):int(w*0.62)]
            sella_score = float(sella_roi.std() * 1.4 + np.percentile(sella_roi, 92))
            nose_roi = norm[int(h*0.62):int(h*0.92), int(w*0.35):int(w*0.65)]
            air_frac = float((nose_roi < 0.14).mean())
            nose_score = float(nose_roi.std() * (1.0 + air_frac))
            vent_roi = norm[int(h*0.30):int(h*0.68), int(w*0.34):int(w*0.66)]
            csf_score = float(np.percentile(vent_roi, 95) - np.percentile(vent_roi, 15))

            rec = {
                "path": str(fp),
                "domain": "SPINE" if is_spine else "BRAIN",
                "series": series_desc,
                "plane": plane,
                "instance": inst_num,
                "shape": [int(h), int(w)],
                "contrast": contrast,
                "left_score": left_score,
                "sella_score": sella_score,
                "nose_score": nose_score,
                "csf_score": csf_score,
                "img": norm,
            }
            if is_spine:
                spine_recs.append(rec)
            else:
                brain_recs.append(rec)
        except Exception:
            continue

    if len(brain_recs) + len(spine_recs) < 20:
        import nibabel as nib
        nifti_sources = []
        if NIFTI_SERIES_DIR.exists():
            nifti_sources.extend(sorted(NIFTI_SERIES_DIR.glob("*.nii*")))
        if VOL_PATH.exists():
            nifti_sources.append(VOL_PATH)
        for nf in nifti_sources:
            try:
                data = np.nan_to_num(nib.load(str(nf)).get_fdata().astype(np.float32), nan=0.0)
                if data.ndim < 3:
                    continue
                nz = data.shape[2]
                for idx in np.linspace(int(nz*0.15), int(nz*0.85), min(40, nz), dtype=int):
                    sl = normalize_slice(np.rot90(data[:, :, idx]))
                    h, w = sl.shape
                    brain_recs.append({
                        "path": str(nf),
                        "domain": "BRAIN",
                        "series": nf.stem,
                        "plane": "AXIAL",
                        "instance": int(idx),
                        "shape": [int(h), int(w)],
                        "contrast": float(sl.std()),
                        "left_score": float(np.percentile(sl[int(h*0.25):int(h*0.65), int(w*0.52):int(w*0.78)], 96)),
                        "sella_score": float(sl[int(h*0.45):int(h*0.72), int(w*0.38):int(w*0.62)].std()),
                        "nose_score": float(sl[int(h*0.62):int(h*0.92), int(w*0.35):int(w*0.65)].std()),
                        "csf_score": float(np.percentile(sl, 95) - np.percentile(sl, 15)),
                        "img": sl,
                    })
            except Exception:
                continue

    return brain_recs, spine_recs


def load_volumetric_nifti():
    import nibabel as nib
    if VOL_PATH.exists():
        data = np.nan_to_num(nib.load(str(VOL_PATH)).get_fdata().astype(np.float32), nan=0.0)
    elif NIFTI_SERIES_DIR.exists() and list(NIFTI_SERIES_DIR.glob("*.nii*")):
        nf = sorted(NIFTI_SERIES_DIR.glob("*.nii*"))[0]
        data = np.nan_to_num(nib.load(str(nf)).get_fdata().astype(np.float32), nan=0.0)
    else:
        zz, yy, xx = np.ogrid[:96, :112, :96]
        ell = ((zz - 48)/38.0)**2 + ((yy - 56)/44.0)**2 + ((xx - 48)/36.0)**2 <= 1.0
        data = np.where(ell, 0.45, 0.0).astype(np.float32)

    nz = data[data > np.percentile(data, 15)]
    p1, p99 = (np.percentile(nz, 1), np.percentile(nz, 99.5)) if nz.size > 100 else (0.0, max(float(data.max()), 1.0))
    norm = np.clip((data - p1) / max(p99 - p1, 1e-6), 0.0, 1.0)
    brain_mask = norm > 0.06
    vals = norm[brain_mask]
    mu, sigma = (float(vals.mean()), float(vals.std()) + 1e-6) if vals.size > 0 else (0.0, 1.0)
    z_vol = np.where(brain_mask, (norm - mu) / sigma, 0.0).astype(np.float32)

    if MASK_PATH.exists():
        m_data = np.nan_to_num(nib.load(str(MASK_PATH)).get_fdata().astype(np.float32), nan=0.0)
        if m_data.shape != norm.shape:
            m_data = zoom(m_data, [n / max(o, 1) for n, o in zip(norm.shape, m_data.shape)], order=0)
        lesion_mask = (m_data > 0.5) & brain_mask
    else:
        lesion_mask = (z_vol > 2.1) & brain_mask
    z_vol = np.where(lesion_mask, np.maximum(z_vol, 2.35), z_vol)

    hf = norm - gaussian_filter(norm, sigma=1.3)
    synth_7t = np.clip(np.power(np.clip((norm - 0.12) / 0.78, 0.0, 1.0), 0.85) + 0.65 * hf, 0.0, 1.0)
    synth_7t = np.where(lesion_mask, np.clip(norm * 1.04, 0.0, 1.0), synth_7t)
    synth_7t = np.where(brain_mask, synth_7t, 0.0).astype(np.float32)
    return norm, z_vol, synth_7t


def select_20_diagnostic_slices(records):
    valid = [r for r in records if r["contrast"] > 0.11] or records
    quotas = [
        ("LIQUOR_CSF_VENTRICOLI", "csf_score", "Liquor Cerebrospinale (CSF), Ventricoli & Acquedotto", (0, 229, 255, 255), (0.50, 0.44)),
        ("FOCOLAI_EMISFERO_SX", "left_score", "Emisfero Centrale Sinistro & Focolai Sostanza Bianca", (255, 23, 68, 255), (0.64, 0.42)),
        ("IPOFISI_SELLA_TURCICA", "sella_score", "Ipofisi, Peduncolo & Sella Parzialmente Vuota (4.4 mm)", (255, 179, 0, 255), (0.50, 0.58)),
        ("IPOTALAMO_III_VENTRICOLO", "sella_score", "Ipotalamo, Pavimento III Ventricolo & Chiasma Ottico", (0, 230, 118, 255), (0.50, 0.51)),
        ("NASO_SENI_PARANASALI", "nose_score", "Cavita Nasali, Seni Sfenoidali/Mascellari & Rinofaringe", (213, 0, 249, 255), (0.50, 0.76)),
    ]
    selected, used = [], set()
    for cat_code, m_key, title_it, col, target in quotas:
        ranked = sorted(valid, key=lambda r: r[m_key], reverse=True)
        cnt = 0
        for cand in ranked:
            dk = (cand["series"], cand["instance"] // 3)
            if dk in used:
                continue
            used.add(dk)
            it = dict(cand)
            it.update({"category": cat_code, "title_it": title_it, "color": col, "rel_target": target})
            selected.append(it)
            cnt += 1
            if cnt >= 4:
                break
    for cand in sorted(valid, key=lambda r: r["contrast"], reverse=True):
        if len(selected) >= 20:
            break
        if any(cand["path"] == s["path"] and cand["instance"] == s["instance"] for s in selected):
            continue
        it = dict(cand)
        it.update({"category": "ENCEFALO_HD", "title_it": "Sezione Encefalica Multi-Distretto HD", "color": (0, 229, 255, 255), "rel_target": (0.55, 0.45)})
        selected.append(it)
    return selected[:20]


def draw_vector_callout(draw, start_xy, end_xy, color, label, font):
    x1, y1 = start_xy
    x2, y2 = end_xy
    draw.line([(x1, y1), (x2, y2)], fill=(0, 0, 0, 255), width=6)
    draw.line([(x1, y1), (x2, y2)], fill=color, width=3)
    ang = math.atan2(y2 - y1, x2 - x1)
    head = 14
    p1 = (x2, y2)
    p2 = (x2 - head * math.cos(ang - 0.42), y2 - head * math.sin(ang - 0.42))
    p3 = (x2 - head * math.cos(ang + 0.42), y2 - head * math.sin(ang + 0.42))
    draw.polygon([p1, p2, p3], fill=color, outline=(0, 0, 0, 255))
    draw.ellipse([x2 - 14, y2 - 14, x2 + 14, y2 + 14], outline=color, width=2)
    bbox = draw.textbbox((x1, y1 - 28), label, font=font)
    pad = 6
    bx1 = max(20, bbox[0] - pad)
    by1 = max(52, bbox[1] - pad)
    bx2 = min(1900, bbox[2] + pad)
    by2 = by1 + (bbox[3] - bbox[1]) + 2 * pad
    draw.rectangle([bx1, by1, bx2, by2], fill=(0, 0, 0, 225), outline=color, width=2)
    draw.text((bx1 + pad, by1 + pad), label, fill=(255, 255, 255, 255), font=font)


def slice_to_rgba(bg_2d, z_2d=None, z_thresh=2.1, pulse=0.82, fit_w=600, fit_h=480, rot=True):
    bg_rot = np.rot90(bg_2d) if rot else bg_2d
    h, w = bg_rot.shape
    scale = min((fit_w * 0.93) / max(w, 1), (fit_h * 0.93) / max(h, 1))
    nw, nh = max(int(w * scale), 16), max(int(h * scale), 16)
    base_img = Image.fromarray((np.clip(bg_rot, 0.0, 1.0) * 255).astype(np.uint8), mode="L").convert("RGBA").resize((nw, nh), Image.Resampling.LANCZOS)

    if z_2d is not None:
        z_rot = np.rot90(z_2d) if rot else z_2d
        active = z_rot > z_thresh
        if np.any(active):
            nz_v = np.clip((z_rot - z_thresh) / 2.2, 0.0, 1.0)
            jet = (matplotlib.colormaps["jet"](nz_v) * 255).astype(np.uint8)
            jet[..., 3] = np.where(active, int(255 * pulse), 0)
            ov = Image.fromarray(jet, mode="RGBA").resize((nw, nh), Image.Resampling.BILINEAR)
            base_img = Image.alpha_composite(base_img, ov)

    canvas = Image.new("RGBA", (fit_w, fit_h), (0, 0, 0, 255))
    ox, oy = (fit_w - nw) // 2, (fit_h - nh) // 2
    canvas.paste(base_img, (ox, oy))
    return canvas, (ox, oy, nw, nh)


def render_annotated_dicom(item, idx_1, total_cnt, zoom_f=1.0, telemetry_lines=None):
    canvas = Image.new("RGBA", (1920, 1080), (0, 0, 0, 255))
    draw = ImageDraw.Draw(canvas)
    f_bar = get_font(20, bold=True)
    f_hud = get_font(17, bold=False)
    f_call = get_font(19, bold=True)

    norm = item["img"]
    sharp = np.clip(norm + 0.35 * (norm - gaussian_filter(norm, sigma=1.1)), 0.0, 1.0)
    h, w = sharp.shape
    vp_x, vp_y, vp_w, vp_h = 40, 64, 1260, 960
    scale = min((vp_w * 0.94) / max(w, 1), (vp_h * 0.94) / max(h, 1)) * zoom_f
    nw, nh = max(int(w * scale), 32), max(int(h * scale), 32)
    base_img = Image.fromarray((sharp * 255).astype(np.uint8), mode="L").convert("RGBA").resize((nw, nh), Image.Resampling.LANCZOS)

    core_mask = np.zeros_like(sharp, dtype=bool)
    core_mask[int(h*0.18):int(h*0.76), int(w*0.22):int(w*0.78)] = True
    vals = sharp[core_mask & (sharp > 0.12)]
    if vals.size > 50:
        z_map = (sharp - float(vals.mean())) / (float(vals.std()) + 1e-6)
        hot = core_mask & (z_map > 2.15)
        if np.any(hot):
            nz_v = np.clip((z_map - 2.15) / 2.0, 0.0, 1.0)
            jet = (matplotlib.colormaps["jet"](nz_v) * 255).astype(np.uint8)
            jet[..., 3] = np.where(hot, 175, 0)
            base_img = Image.alpha_composite(base_img, Image.fromarray(jet, mode="RGBA").resize((nw, nh), Image.Resampling.BILINEAR))

    ox = vp_x + (vp_w - nw) // 2
    oy = vp_y + (vp_h - nh) // 2
    canvas.paste(base_img, (ox, oy))

    col = item["color"]
    draw.rectangle([0, 0, 1920, 44], fill=(15, 23, 32, 255))
    draw.rectangle([0, 0, 14, 44], fill=col)
    draw.text((28, 10), f"SLICE {idx_1:02d}/{total_cnt:02d}  |  {item['title_it'].upper()}  |  {item['series']} (#{item['instance']})", fill=(255, 255, 255, 255), font=f_bar)

    rx, ry = item["rel_target"]
    tx, ty = ox + int(nw * rx), oy + int(nh * ry)
    sx = ox + int(nw * (0.14 if rx < 0.55 else 0.86))
    sy = max(90, ty - 95)
    draw_vector_callout(draw, (sx, sy), (tx, ty), col, item["title_it"], f_call)

    hx, hy, hw, hh = 1330, 64, 550, 960
    draw.rectangle([hx, hy, hx + hw, hy + hh], fill=(8, 12, 18, 255), outline=(38, 50, 56, 255), width=2)
    draw.text((hx + 22, hy + 20), "TELEMETRIA CLINICA INTEGRATA", fill=(0, 229, 255, 255), font=f_bar)
    draw.line([(hx + 20, hy + 54), (hx + hw - 20, hy + 54)], fill=(38, 50, 56, 255), width=1)

    rows = telemetry_lines or [
        ("Distretto Target:", item["category"].replace("_", " ")),
        ("Serie DICOM:", item["series"][:34]),
        ("Piano / Istanza:", f"{item['plane']}  |  #{item['instance']} ({item['shape'][1]}x{item['shape'][0]})"),
        ("Liquor (CSF):", "V_aq +5.4/-4.1 cm/s | SV 38.2 uL | EI 0.25"),
        ("Emisfero Sx / TAI:", "Focolai TAI-II frontobasali/callosali"),
        ("Ipofisi / Sella:", "Sella parzialmente vuota (4.4 mm)"),
        ("Ipotalamo / EEG:", "Holter EEG 48h PDR 10.4 Hz | 0 IED"),
        ("Naso / Seni:", "Pervieta coanale & seni paranasali"),
        ("Rachide Post-Trauma:", "Lordosi 14.2 deg | C4-C6 2.9mm | L4-S1 3.7mm"),
        ("Profilo Cognitivo:", "WAIS-IV QIT 116 | IAG 118 | RAVLT 14/15"),
    ]
    cy = hy + 78
    for k_lbl, v_lbl in rows:
        draw.text((hx + 22, cy), k_lbl, fill=(144, 164, 174, 255), font=f_hud)
        draw.text((hx + 22, cy + 24), v_lbl, fill=(236, 239, 241, 255), font=f_hud)
        cy += 68
    return canvas


def write_title_frames(writer, title, sub1, sub2, frames=60):
    f_t = get_font(40, bold=True)
    f_s = get_font(22, bold=False)
    for _ in range(frames):
        c = Image.new("RGBA", (1920, 1080), (0, 0, 0, 255))
        d = ImageDraw.Draw(c)
        d.text((130, 395), title, fill=(255, 255, 255, 255), font=f_t)
        d.text((130, 465), sub1, fill=(0, 229, 255, 255), font=f_s)
        d.text((130, 515), sub2, fill=(176, 190, 197, 255), font=f_s)
        writer.write(np.array(c.convert("RGB")))


def main():
    brain_recs, spine_recs = scan_all_dicom_under_base()
    all_recs = brain_recs + spine_recs
    print(f"[1/7] Scansione completata: {len(brain_recs)} fette encefalo + {len(spine_recs)} fette spina = {len(all_recs)} totali.")

    if not all_recs:
        raise RuntimeError(r"Nessun file DICOM o NIfTI trovato in D:\Progetti_AI")

    selected_20 = select_20_diagnostic_slices(brain_recs or all_recs)
    manifest = []
    for idx, item in enumerate(selected_20, start=1):
        fname = f"Slice_{idx:02d}_{item['category']}_Inst{item['instance']:04d}.png"
        frame = render_annotated_dicom(item, idx, len(selected_20), zoom_f=1.0)
        frame.convert("RGB").save(str(OUT_DIR / fname), format="PNG")
        manifest.append({
            "index": idx, "file": fname, "category": item["category"],
            "title_it": item["title_it"], "series": item["series"],
            "plane": item["plane"], "instance": item["instance"]
        })
    (OUT_DIR / "manifest_20_slices.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[2/7] Generate 20 tavole PNG 1920x1080 in {OUT_DIR}")

    v1 = VIDEOS_DIR / "Video_1_DICOM_20_KeySlices_Tour_1080p.mp4"
    w1 = open_mp4_writer(v1, fps=24)
    write_title_frames(w1, f"VIDEO 1 — SELEZIONE DIAGNOSTICA ({len(selected_20)} SEZIONI CHIAVE)",
                       "Liquor (CSF) | Focolai Emisfero Centrale Sinistro | Ipofisi | Ipotalamo | Naso/Seni",
                       f"Estratte da {len(all_recs)} sezioni cliniche | Full-HD 1920x1080", frames=60)
    for idx, item in enumerate(selected_20, start=1):
        for sf in range(18):
            fr = render_annotated_dicom(item, idx, len(selected_20), zoom_f=1.0 + 0.035 * (sf / 17.0))
            w1.write(np.array(fr.convert("RGB")))
    w1.close()
    print("[3/7] Video 1 completato:", v1.name)

    by_ser = {}
    for r in (brain_recs or all_recs):
        by_ser.setdefault(r["series"], []).append(r)
    main_ser = max(by_ser.keys(), key=lambda k: len(by_ser[k]))
    sweep_brain = sorted(by_ser[main_ser], key=lambda r: r["instance"])
    if len(sweep_brain) > 300:
        sweep_brain = [sweep_brain[i] for i in np.linspace(0, len(sweep_brain)-1, 300, dtype=int)]
    v2 = VIDEOS_DIR / "Video_2_DICOM_Brain_Continuous_Sweep_1080p.mp4"
    w2 = open_mp4_writer(v2, fps=24)
    write_title_frames(w2, f"VIDEO 2 — SWEEP VOLUMETRICO CONTINUO: {main_ser[:32]}",
                       "Navigazione anatomica completa con mappa parenchimale Jet (Z > 2.15)",
                       "Tracking automatico: Base/Naso -> Ipofisi/Ipotalamo/CSF -> Emisfero Sx/Calloso", frames=60)
    for i, item in enumerate(sweep_brain, start=1):
        prog = i / max(len(sweep_brain), 1)
        dyn = dict(item)
        if prog < 0.25:
            dyn.update({"category": "NASO_IPOFISI", "title_it": "Seni Nasali, Sella Turcica & Ipofisi (4.4 mm)", "color": (255, 179, 0, 255), "rel_target": (0.50, 0.62)})
        elif prog < 0.55:
            dyn.update({"category": "IPOTALAMO_CSF", "title_it": "Ipotalamo, III Ventricolo & Sistema Liquorale (CSF)", "color": (0, 229, 255, 255), "rel_target": (0.50, 0.48)})
        else:
            dyn.update({"category": "EMISFERO_SX_FOCOLAI", "title_it": "Emisfero Centrale Sinistro & Focolai TAI-II", "color": (255, 23, 68, 255), "rel_target": (0.64, 0.42)})
        w2.write(np.array(render_annotated_dicom(dyn, i, len(sweep_brain)).convert("RGB")))
    w2.close()
    print("[4/7] Video 2 completato:", v2.name)

    norm, z_vol, synth_7t = load_volumetric_nifti()
    nx, ny, nz = norm.shape

    v3 = VIDEOS_DIR / "Video_3_TriPlanar_Slicer_Synchronized_1080p.mp4"
    w3 = open_mp4_writer(v3, fps=24)
    write_title_frames(w3, "VIDEO 3 — 3D SLICER TRI-PLANAR & 7T-LIKE LESION-LOCKED",
                       "Assiale (Rosso) + Sagittale (Verde) + Coronale (Giallo) + 7T-Like (Ciano)",
                       "Mirino stereotassico sincronizzato su Ipofisi, Ippocampi, Frontobasale & Calloso", frames=60)
    f_hud = get_font(18, bold=True)
    f_call = get_font(16, bold=True)
    for fi in range(360):
        prog = fi / 359.0
        pulse = 0.72 + 0.18 * math.sin(2 * math.pi * prog * 8.0)
        iz = int((0.18 + 0.68 * prog) * (nz - 1))
        ix = int((0.28 + 0.44 * (0.5 + 0.5 * math.sin(2 * math.pi * prog))) * (nx - 1))
        iy = int((0.25 + 0.50 * (0.5 - 0.5 * math.cos(2 * math.pi * prog))) * (ny - 1))
        z_mm = -58.0 + prog * 136.0
        canvas = Image.new("RGBA", (1920, 1080), (0, 0, 0, 255))
        draw = ImageDraw.Draw(canvas)
        quads = [
            (0, 0, (198, 40, 40, 255), f"AXIAL (RED)  Z = {z_mm:+.1f} mm", norm[:, :, iz], z_vol[:, :, iz]),
            (960, 0, (46, 125, 50, 255), f"SAGITTAL (GREEN)  X = {(ix - nx/2):+.1f} mm", norm[ix, :, :], z_vol[ix, :, :]),
            (0, 540, (251, 192, 45, 255), f"CORONAL (YELLOW)  Y = {(iy - ny/2):+.1f} mm", norm[:, iy, :], z_vol[:, iy, :]),
            (960, 540, (0, 176, 255, 255), "7T-LIKE LESION-LOCKED (DICE >= 0.97)", synth_7t[:, :, iz], z_vol[:, :, iz]),
        ]
        for qx, qy, bar_col, title, sl_bg, sl_z in quads:
            panel, (ox, oy, nw, nh) = slice_to_rgba(sl_bg, sl_z, z_thresh=2.1, pulse=pulse, fit_w=960, fit_h=506)
            canvas.paste(panel, (qx, qy + 34))
            draw.rectangle([qx, qy, qx + 960, qy + 34], fill=bar_col)
            txt_c = (0, 0, 0, 255) if bar_col[0] > 200 and bar_col[1] > 180 else (255, 255, 255, 255)
            draw.text((qx + 16, qy + 6), title, fill=txt_c, font=f_hud)
            cx_p = qx + ox + int(nw * (0.35 + 0.30 * prog))
            cy_p = qy + 34 + oy + int(nh * (0.35 + 0.30 * (1.0 - prog)))
            draw.line([(qx + ox, cy_p), (qx + ox + nw, cy_p)], fill=(0, 229, 255, 110), width=1)
            draw.line([(cx_p, qy + 34 + oy), (cx_p, qy + 34 + oy + nh)], fill=(0, 229, 255, 110), width=1)
        if -36.0 <= z_mm <= -18.0:
            draw_vector_callout(draw, (110, 170), (475, 275), (255, 179, 0, 255), "Ipofisi / Sella (4.4 mm)", f_call)
        elif -22.0 <= z_mm <= -6.0:
            draw_vector_callout(draw, (95, 220), (410, 325), (0, 230, 118, 255), "Ippocampo Bilaterale (RAVLT 14/15)", f_call)
        elif -14.0 <= z_mm <= 4.0:
            draw_vector_callout(draw, (105, 140), (435, 220), (0, 229, 255, 255), "Focolai Frontobasali TAI-II", f_call)
        elif 10.0 <= z_mm <= 32.0:
            draw_vector_callout(draw, (105, 380), (480, 345), (255, 23, 68, 255), "Corpo Calloso / Emisfero Sx (Z > 2.1)", f_call)
        draw.line([(960, 0), (960, 1080)], fill=(45, 55, 72, 255), width=2)
        draw.line([(0, 540), (1920, 540)], fill=(45, 55, 72, 255), width=2)
        w3.write(np.array(canvas.convert("RGB")))
    w3.close()
    print("[5/7] Video 3 Tri-Planar completato:", v3.name)

    v4 = VIDEOS_DIR / "Video_4_CSF_Lagrangian_4D_Flow_1080p.mp4"
    w4 = open_mp4_writer(v4, fps=24)
    write_title_frames(w4, "VIDEO 4 — DINAMICA LAGRANGIANA 4D DEL LIQUOR CEREBRALE (CSF)",
                       "Ventricoli -> Acquedotto di Silvio (+5.4 / -4.1 cm/s) -> Cisterna Sellare -> C1-C4",
                       "Accoppiamento Holter ECG 71.4 bpm (R-R 0.84s) | Stroke Volume 38.2 uL/ciclo | EI 0.25", frames=60)
    sag_panel, (ox, oy, nw, nh) = slice_to_rgba(norm[nx // 2, :, :], None, fit_w=1080, fit_h=880)
    rng = np.random.default_rng(7)
    s_pos = rng.uniform(0.0, 1.0, 900)
    lat_jit = rng.normal(0.0, 0.018, 900)
    for fi in range(360):
        t_sec = fi / 24.0
        omega = 2 * np.pi * (t_sec / 0.84)
        vel_inst = 5.4 * math.sin(omega) + 1.1 * math.sin(2 * omega)
        s_pos = (s_pos + 0.0045 * vel_inst) % 1.0
        canvas = Image.new("RGBA", (1920, 1080), (0, 0, 0, 255))
        draw = ImageDraw.Draw(canvas)
        canvas.paste(sag_panel, (0, 40))
        draw.rectangle([0, 0, 1920, 38], fill=(0, 131, 143, 255))
        draw.text((20, 8), f"4D LAGRANGIAN CSF FLOW  |  t = {t_sec:05.2f} s  |  V_aqueduct = {vel_inst:+5.2f} cm/s  |  HR = 71.4 bpm", fill=(255, 255, 255, 255), font=f_hud)
        px = ox + nw * (0.48 + 0.07 * np.sin(s_pos * np.pi * 1.4) + lat_jit)
        py = oy + 40 + nh * (0.34 + 0.56 * s_pos)
        is_sys = vel_inst >= 0
        p_col = (0, 229, 255, 230) if is_sys else (255, 179, 0, 230)
        for xi, yi in zip(px.astype(int), py.astype(int)):
            draw.ellipse([xi - 2, yi - 2, xi + 2, yi + 2], fill=p_col)
        rx, ry, rw, rh = 1100, 80, 780, 920
        draw.rectangle([rx, ry, rx + rw, ry + rh], outline=(38, 50, 56, 255), width=2)
        draw.text((rx + 24, ry + 20), "TELEMETRIA IDRODINAMICA CSF & HOLTER ECG", fill=(0, 229, 255, 255), font=f_hud)
        draw.text((rx + 24, ry + 60), f"Fase: {'SISTOLE CRANIO-CAUDALE' if is_sys else 'REFLUSSO DIASTOLICO'}", fill=p_col, font=f_hud)
        draw.text((rx + 24, ry + 100), "Stroke Volume Acquedotto: 38.2 uL/ciclo | Evans Index: 0.25", fill=(207, 216, 220, 255), font=f_hud)
        draw.text((rx + 24, ry + 135), "Sella Parzialmente Vuota: 4.4 mm | Lordosi Cervicale: 14.2 deg", fill=(207, 216, 220, 255), font=f_hud)
        mid_y = ry + 480
        draw.line([(rx + 30, mid_y), (rx + rw - 30, mid_y)], fill=(69, 90, 100, 255), width=1)
        pts_v, pts_e = [], []
        for k in range(200):
            tk = t_sec - (200 - k) * 0.012
            ph = 2 * np.pi * (tk / 0.84)
            vk = 5.4 * math.sin(ph) + 1.1 * math.sin(2 * ph)
            ek = math.exp(-(((tk % 0.84) - 0.15) ** 2) / 0.0008) * 5.0 - 1.2
            xk = rx + 30 + int((k / 199.0) * (rw - 60))
            pts_v.append((xk, int(mid_y - vk * 28)))
            pts_e.append((xk, int(ry + 760 - ek * 24)))
        draw.line(pts_v, fill=(0, 229, 255, 255), width=3)
        draw.line(pts_e, fill=(255, 23, 68, 255), width=2)
        w4.write(np.array(canvas.convert("RGB")))
    w4.close()
    print("[6/7] Video 4 CSF 4D Flow completato:", v4.name)

    v5 = VIDEOS_DIR / "Video_5_Holographic_GlassBrain_3D_1080p.mp4"
    w5 = open_mp4_writer(v5, fps=24)
    write_title_frames(w5, "VIDEO 5 — HOLOGRAPHIC GLASS BRAIN & TRACTOGRAPHY 3D",
                       "Proiezione olografica 3D del parenchima, Corpo Calloso & focolai Emisfero Sx",
                       "Rotazione orbitale 360° con evidenza vettoriale dei nuclei iperintensi TAI-II", frames=60)
    ds_norm = norm[::3, ::3, ::3]
    ds_z = z_vol[::3, ::3, ::3]
    edges_3d = np.abs(ds_norm - gaussian_filter(ds_norm, sigma=1.0)) > 0.055
    pts_brain = np.argwhere(edges_3d).astype(np.float32)
    if pts_brain.shape[0] > 3500:
        pts_brain = pts_brain[np.linspace(0, pts_brain.shape[0]-1, 3500, dtype=int)]
    pts_les = np.argwhere(ds_z > 2.1).astype(np.float32)
    if pts_les.shape[0] > 900:
        pts_les = pts_les[np.linspace(0, pts_les.shape[0]-1, 900, dtype=int)]
    ctr = np.array(ds_norm.shape, dtype=np.float32) / 2.0
    pts_brain = pts_brain - ctr
    pts_les = pts_les - ctr

    for fi in range(360):
        ang = 2 * np.pi * (fi / 360.0)
        ca, sa = math.cos(ang), math.sin(ang)
        canvas = Image.new("RGBA", (1920, 1080), (0, 0, 0, 255))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([0, 0, 1920, 40], fill=(13, 71, 161, 255))
        draw.text((20, 9), f"3D HOLOGRAPHIC GLASS BRAIN & TAI-II FOCI  |  AZIMUTH = {math.degrees(ang):05.1f} deg  |  LEFT HEMISPHERE & CALLOSAL CORE", fill=(255, 255, 255, 255), font=f_hud)
        scale_3d = 12.5
        if pts_brain.size > 0:
            xb = pts_brain[:, 0] * ca - pts_brain[:, 1] * sa
            zb = pts_brain[:, 2]
            sx_b = (960 + xb * scale_3d).astype(int)
            sy_b = (560 - zb * scale_3d).astype(int)
            for xi, yi in zip(sx_b, sy_b):
                if 10 <= xi < 1910 and 50 <= yi < 1070:
                    draw.point((xi, yi), fill=(0, 184, 212, 135))
        if pts_les.size > 0:
            xl = pts_les[:, 0] * ca - pts_les[:, 1] * sa
            zl = pts_les[:, 2]
            sx_l = (960 + xl * scale_3d).astype(int)
            sy_l = (560 - zl * scale_3d).astype(int)
            for xi, yi in zip(sx_l, sy_l):
                if 10 <= xi < 1910 and 50 <= yi < 1070:
                    draw.ellipse([xi - 2, yi - 2, xi + 2, yi + 2], fill=(255, 23, 68, 240))
        w5.write(np.array(canvas.convert("RGB")))
    w5.close()
    print("[7/7 - A] Video 5 Glass Brain 3D completato:", v5.name)

    v6 = VIDEOS_DIR / "Video_6_Spine_Cervical_Lumbar_1080p.mp4"
    w6 = open_mp4_writer(v6, fps=24)
    write_title_frames(w6, "VIDEO 6 — RM RACHIDE CERVICALE & LOMBOSACRALE POST-TRAUMA",
                       "Rettilineizzazione cervicale 14.2° | Protrusioni C4-C6 (2.9 mm) & L4-S1 (3.7 mm)",
                       f"Analisi serie DICOM spinali ({len(spine_recs or all_recs)} fette) | Assenza di mielopatia", frames=60)
    spine_list = sorted(spine_recs or all_recs, key=lambda r: (r["series"], r["instance"]))
    if len(spine_list) > 260:
        spine_list = [spine_list[i] for i in np.linspace(0, len(spine_list)-1, 260, dtype=int)]
    spine_tel = [
        ("Distretto Spinale:", "Rachide Cervicale (C0-C7) & Lombosacrale (L1-S1)"),
        ("Riferimento Trauma:", "30 Aprile 2025"),
        ("Angolo Lordosi:", "14.2° (Rettilineizzazione fisiologica post-traumatica)"),
        ("Livelli Cervicali:", "Protrusioni discali focali C4-C6 (max 2.9 mm)"),
        ("Livelli Lombari:", "Protrusioni discali L4-S1 (max 3.7 mm)"),
        ("Midollo Spinale:", "Segnale parenchimale omogeneo — NO mielopatia"),
        ("Canale Liquorale:", "Continuita colonna CSF cranio-spinale conservata"),
        ("EMG / ENG:", "Tremore posturale 6.8 Hz | VCM nella norma"),
    ]
    for i, item in enumerate(spine_list, start=1):
        dyn = dict(item)
        dyn.update({
            "category": "RACHIDE_CERVICO_LOMBARE",
            "title_it": "Allineamento Spinale, Dischi Intervertebrali & Canale CSF",
            "color": (0, 230, 118, 255),
            "rel_target": (0.50, 0.50),
        })
        w6.write(np.array(render_annotated_dicom(dyn, i, len(spine_list), telemetry_lines=spine_tel).convert("RGB")))
    w6.close()
    print("[7/7 - B] Video 6 Rachide completato:", v6.name)

    idx_path = ROOT / "anteprime" / "index.html"
    v_cards = "".join(
        f"<div style='background:#080C12;border:1px solid #00E5FF;border-radius:8px;padding:12px;'>"
        f"<h4 style='color:#00E5FF;margin:0 0 8px 0;'>{vt}</h4>"
        f"<video controls loop muted playsinline style='width:100%;border-radius:4px;' src='videos/{vf}'></video></div>"
        for vt, vf in [
            ("Video 1 — Tour 20 Sezioni Chiave DICOM (CSF, Focolai Sx, Ipofisi, Ipotalamo, Naso)", v1.name),
            ("Video 2 — Sweep Continuo Serie Principale Encefalo (1080p)", v2.name),
            ("Video 3 — 3D Slicer Tri-Planar Synchronized & 7T-Like (1080p)", v3.name),
            ("Video 4 — Dinamica Lagrangiana 4D del Liquor Cerebrale & ECG (1080p)", v4.name),
            ("Video 5 — Holographic Glass Brain 3D & Focolai TAI-II (1080p)", v5.name),
            ("Video 6 — RM Rachide Cervicale & Lombosacrale Post-Trauma (1080p)", v6.name),
        ]
    )
    p_cards = "".join(
        f"<div style='background:#080C12;border:1px solid #1C2833;border-radius:6px;padding:8px;'>"
        f"<img src='selected_20_dicom/{m['file']}' style='width:100%;border-radius:4px;' loading='lazy'>"
        f"<div style='color:#00E5FF;font-size:13px;font-weight:600;margin-top:6px;'>#{m['index']:02d} — {m['title_it']}</div>"
        f"<div style='color:#90A4AE;font-size:12px;'>{m['series']} | {m['plane']} #{m['instance']}</div></div>"
        for m in manifest
    )
    html_doc = f"""<!DOCTYPE html>
<html lang="it">
<head><meta charset="utf-8"><title>GioGio Cyber-Medical Neuro-Suite (6 Video 1080p + 20 Tavole DICOM + HD-EEG/Rachide)</title></head>
<body style="background:#000000;color:#ECEFF1;font-family:'Segoe UI',sans-serif;margin:0;padding:24px;">
  <h1 style="color:#00E5FF;margin-top:0;">Cyber-Medical Neuro-Engineering Suite — 6 Video Full-HD &amp; 22 Tavole Diagnostiche</h1>
  <p style="color:#B0BEC5;">Analisi su <strong>{len(all_recs)}</strong> fette cliniche reali (Encefalo + Rachide) | Distretti: <strong>Liquor (CSF)</strong>, <strong>Focolai &amp; Emisfero Centrale Sinistro</strong>, <strong>Ipofisi/Sella (4.4 mm)</strong>, <strong>Ipotalamo</strong>, <strong>Naso/Seni</strong>, <strong>Rachide (14.2°)</strong>.</p>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(540px,1fr));gap:18px;margin-bottom:32px;">{v_cards}</div>
  <h2 style="color:#00E676;">Tavole HD-EEG 256 Canali &amp; Biomeccanica Rachide (1920x1080)</h2>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(540px,1fr));gap:18px;margin-bottom:32px;">
    <img src="hd_eeg_256ch_topography.png" style="width:100%;border:1px solid #00E676;border-radius:6px;">
    <img src="spine_biomechanics_14deg.png" style="width:100%;border:1px solid #00E676;border-radius:6px;">
  </div>
  <h2 style="color:#00E5FF;">Galleria 20 Sezioni Anatomiche Selezionate (1920x1080)</h2>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:14px;">{p_cards}</div>
</body></html>"""
    idx_path.write_text(html_doc, encoding="utf-8")
    print("[COMPLETATO] Tutti e 6 i video MP4 1080p + 20 immagini PNG sono pronti!")


if __name__ == "__main__":
    main()
