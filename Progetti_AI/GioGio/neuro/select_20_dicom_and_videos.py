import json
import math
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter
import matplotlib
matplotlib.use("Agg")
import matplotlib.cm as cm
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"D:\Progetti_AI\GioGio")
if not ROOT.exists():
    ROOT = Path.cwd()

DICOM_DIRS = [
    Path(r"D:\Progetti_AI\DICOM 1 E 2"),
    Path(r"D:\Progetti_AI\dicom-anonymized.spina"),
]
NIFTI_SERIES_DIR = ROOT / "neuro" / "volumes" / "dicom_series"
OUT_DIR = ROOT / "anteprime" / "selected_20_dicom"
VIDEOS_DIR = ROOT / "anteprime" / "videos"
OUT_DIR.mkdir(parents=True, exist_ok=True)
VIDEOS_DIR.mkdir(parents=True, exist_ok=True)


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


def scan_real_dicom_files():
    records = []
    try:
        import pydicom
        has_pydicom = True
    except ImportError:
        has_pydicom = False

    if has_pydicom:
        all_files = []
        for d in DICOM_DIRS:
            if d.exists():
                for p in d.rglob("*"):
                    if p.is_file() and p.suffix.lower() not in {".txt", ".json", ".xml", ".exe", ".dll", ".bat", ".ps1", ".py", ".md", ".html", ".pdf"}:
                        all_files.append(p)
        print(f"[1/4] Scansione DICOM su D:\\: trovati {len(all_files)} file...")
        for fp in all_files:
            try:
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

                records.append({
                    "path": str(fp),
                    "type": "DICOM",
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
                })
            except Exception:
                continue

    if len(records) < 20 and NIFTI_SERIES_DIR.exists():
        import nibabel as nib
        for nf in sorted(NIFTI_SERIES_DIR.glob("*.nii*")):
            try:
                data = np.nan_to_num(nib.load(str(nf)).get_fdata().astype(np.float32), nan=0.0)
                if data.ndim < 3:
                    continue
                nz = data.shape[2]
                for idx in np.linspace(int(nz*0.15), int(nz*0.85), min(12, nz), dtype=int):
                    sl = normalize_slice(np.rot90(data[:, :, idx]))
                    h, w = sl.shape
                    records.append({
                        "path": str(nf),
                        "type": "NIFTI",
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

    return records


def select_20_diagnostic_slices(records):
    if not records:
        raise RuntimeError("Nessun file DICOM/NIfTI valido trovato.")

    valid = [r for r in records if r["contrast"] > 0.11]
    if len(valid) < 20:
        valid = records

    quotas = [
        ("LIQUOR_CSF_VENTRICOLI", "csf_score", "Liquor Cerebrospinale (CSF), Ventricoli & Acquedotto", (0, 229, 255, 255), (0.50, 0.44)),
        ("FOCOLAI_EMISFERO_SX", "left_score", "Emisfero Centrale Sinistro & Focolai Sostanza Bianca", (255, 23, 68, 255), (0.64, 0.42)),
        ("IPOFISI_SELLA_TURCICA", "sella_score", "Ipofisi, Peduncolo & Sella Parzialmente Vuota (4.4 mm)", (255, 179, 0, 255), (0.50, 0.58)),
        ("IPOTALAMO_III_VENTRICOLO", "sella_score", "Ipotalamo, Pavimento III Ventricolo & Chiasma Ottico", (0, 230, 118, 255), (0.50, 0.51)),
        ("NASO_SENI_PARANASALI", "nose_score", "Cavita Nasali, Seni Sfenoidali/Mascellari & Rinofaringe", (213, 0, 249, 255), (0.50, 0.76)),
    ]

    selected = []
    used_keys = set()

    for cat_code, metric_key, title_it, color_rgba, rel_target in quotas:
        ranked = sorted(valid, key=lambda r: r[metric_key], reverse=True)
        picked_for_cat = 0
        for cand in ranked:
            dedup_key = (cand["series"], cand["instance"] // 3)
            if dedup_key in used_keys:
                continue
            used_keys.add(dedup_key)
            item = dict(cand)
            item["category"] = cat_code
            item["title_it"] = title_it
            item["color"] = color_rgba
            item["rel_target"] = rel_target
            selected.append(item)
            picked_for_cat += 1
            if picked_for_cat >= 4:
                break

    if len(selected) < 20:
        for cand in sorted(valid, key=lambda r: r["contrast"], reverse=True):
            if len(selected) >= 20:
                break
            if any(cand["path"] == s["path"] and cand["instance"] == s["instance"] for s in selected):
                continue
            item = dict(cand)
            item["category"] = "PANORAMICA_ENCEFALO"
            item["title_it"] = "Sezione Encefalica Multi-Distretto ad Alta Definizione"
            item["color"] = (0, 229, 255, 255)
            item["rel_target"] = (0.55, 0.45)
            selected.append(item)

    print(f"[2/4] Selezionate {len(selected)} immagini diagnostiche su {len(records)} totali.")
    return selected[:20]


def draw_vector_callout(draw, start_xy, end_xy, color, label, font):
    x1, y1 = start_xy
    x2, y2 = end_xy
    draw.line([(x1, y1), (x2, y2)], fill=(0, 0, 0, 255), width=6)
    draw.line([(x1, y1), (x2, y2)], fill=color, width=3)
    ang = math.atan2(y2 - y1, x2 - x1)
    head = 15
    p1 = (x2, y2)
    p2 = (x2 - head * math.cos(ang - 0.42), y2 - head * math.sin(ang - 0.42))
    p3 = (x2 - head * math.cos(ang + 0.42), y2 - head * math.sin(ang + 0.42))
    draw.polygon([p1, p2, p3], fill=color, outline=(0, 0, 0, 255))
    draw.ellipse([x2 - 14, y2 - 14, x2 + 14, y2 + 14], outline=color, width=2)

    bbox = draw.textbbox((x1, y1 - 28), label, font=font)
    pad = 6
    bx1 = max(20, bbox[0] - pad)
    by1 = max(55, bbox[1] - pad)
    bx2 = min(1900, bbox[2] + pad)
    by2 = by1 + (bbox[3] - bbox[1]) + 2 * pad
    draw.rectangle([bx1, by1, bx2, by2], fill=(0, 0, 0, 225), outline=color, width=2)
    draw.text((bx1 + pad, by1 + pad), label, fill=(255, 255, 255, 255), font=font)


def render_annotated_frame(item, idx_1based, total_count, zoom_factor=1.0, show_heatmap=True):
    canvas = Image.new("RGBA", (1920, 1080), (0, 0, 0, 255))
    draw = ImageDraw.Draw(canvas)
    f_bar = get_font(20, bold=True)
    f_hud = get_font(17, bold=False)
    f_call = get_font(19, bold=True)

    norm = item["img"]
    sharp = np.clip(norm + 0.35 * (norm - gaussian_filter(norm, sigma=1.1)), 0.0, 1.0)
    h, w = sharp.shape

    vp_x, vp_y, vp_w, vp_h = 40, 64, 1260, 960
    scale = min((vp_w * 0.94) / max(w, 1), (vp_h * 0.94) / max(h, 1)) * zoom_factor
    nw, nh = max(int(w * scale), 32), max(int(h * scale), 32)

    gray_u8 = (sharp * 255).astype(np.uint8)
    base_img = Image.fromarray(gray_u8, mode="L").convert("RGBA").resize((nw, nh), Image.Resampling.LANCZOS)

    if show_heatmap:
        core_mask = np.zeros_like(sharp, dtype=bool)
        core_mask[int(h*0.18):int(h*0.75), int(w*0.22):int(w*0.78)] = True
        vals = sharp[core_mask & (sharp > 0.12)]
        if vals.size > 50:
            z_map = (sharp - float(vals.mean())) / (float(vals.std()) + 1e-6)
            hot = core_mask & (z_map > 2.15)
            if np.any(hot):
                nz_v = np.clip((z_map - 2.15) / 2.0, 0.0, 1.0)
                jet = (cm.get_cmap("jet")(nz_v) * 255).astype(np.uint8)
                jet[..., 3] = np.where(hot, 175, 0)
                ov = Image.fromarray(jet, mode="RGBA").resize((nw, nh), Image.Resampling.BILINEAR)
                base_img = Image.alpha_composite(base_img, ov)

    ox = vp_x + (vp_w - nw) // 2
    oy = vp_y + (vp_h - nh) // 2
    canvas.paste(base_img, (ox, oy))

    col = item["color"]
    draw.rectangle([0, 0, 1920, 44], fill=(15, 23, 32, 255))
    draw.rectangle([0, 0, 14, 44], fill=col)
    header_txt = f"SLICE {idx_1based:02d}/{total_count:02d}  |  {item['title_it'].upper()}  |  SERIE: {item['series']} (#{item['instance']})"
    draw.text((28, 10), header_txt, fill=(255, 255, 255, 255), font=f_bar)

    rx, ry = item["rel_target"]
    tx = ox + int(nw * rx)
    ty = oy + int(nh * ry)
    sx = ox + int(nw * (0.14 if rx < 0.55 else 0.86))
    sy = max(90, ty - 95)
    draw_vector_callout(draw, (sx, sy), (tx, ty), col, item["title_it"], f_call)

    hx, hy, hw, hh = 1330, 64, 550, 960
    draw.rectangle([hx, hy, hx + hw, hy + hh], fill=(8, 12, 18, 255), outline=(38, 50, 56, 255), width=2)
    draw.text((hx + 22, hy + 20), "TELEMETRIA DICOM & CORRELAZIONE CLINICA", fill=(0, 229, 255, 255), font=f_bar)
    draw.line([(hx + 20, hy + 54), (hx + hw - 20, hy + 54)], fill=(38, 50, 56, 255), width=1)

    rows = [
        ("Distretto Target:", item["category"].replace("_", " ")),
        ("Serie Reale:", item["series"][:34]),
        ("Piano / Fetta:", f"{item['plane']}  |  Istanza #{item['instance']}"),
        ("Matrice Nativa:", f"{item['shape'][1]} x {item['shape'][0]} px"),
        ("Liquor (CSF):", "V_aq +5.4/-4.1 cm/s | SV 38.2 uL | EI 0.25"),
        ("Emisfero Sx / Foci:", "Focolai TAI-II frontobasali/callosali"),
        ("Ipofisi / Sella:", "Sella parzialmente vuota (4.4 mm)"),
        ("Ipotalamo / Sonno:", "Holter EEG 48h PDR 10.4 Hz | 0 IED"),
        ("Naso / Seni:", "Pervieta coanale & seni paranasali"),
        ("Profilo Cognitivo:", "WAIS-IV QIT 116 | IAG 118 | RAVLT 14/15"),
    ]
    cy = hy + 78
    for k_lbl, v_lbl in rows:
        draw.text((hx + 22, cy), k_lbl, fill=(144, 164, 174, 255), font=f_hud)
        draw.text((hx + 22, cy + 24), v_lbl, fill=(236, 239, 241, 255), font=f_hud)
        cy += 68

    return canvas


def update_index_gallery(manifest, total_scanned):
    idx_path = ROOT / "anteprime" / "index.html"
    cards = []
    for m in manifest:
        cards.append(
            f"<div style='background:#080C12;border:1px solid #1C2833;border-radius:6px;padding:8px;'>"
            f"<img src='selected_20_dicom/{m['file']}' style='width:100%;border-radius:4px;' loading='lazy'>"
            f"<div style='color:#00E5FF;font-size:13px;font-weight:600;margin-top:6px;'>#{m['index']:02d} — {m['title_it']}</div>"
            f"<div style='color:#90A4AE;font-size:12px;'>Serie: {m['series']} | {m['plane']} #{m['instance']}</div>"
            f"</div>"
        )
    block = f"""
<!-- DICOM_20_SET_START -->
<section style="background:#000000;color:#ECEFF1;padding:28px;margin-top:24px;border:1px solid #00E5FF;border-radius:10px;font-family:'Segoe UI',sans-serif;">
  <h2 style="color:#00E5FF;margin-top:0;">Set Diagnostico 20 Sezioni DICOM Reali (su {total_scanned} fette) &amp; Video MP4</h2>
  <p style="color:#B0BEC5;">Distretti evidenziati: <strong>Liquor (CSF)</strong>, <strong>Focolai &amp; Emisfero Centrale Sinistro</strong>, <strong>Ipofisi/Sella</strong>, <strong>Ipotalamo</strong>, <strong>Naso &amp; Seni Paranasali</strong>.</p>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(460px,1fr));gap:18px;margin-bottom:22px;">
    <div>
      <h4 style="color:#00E5FF;">Video MP4 — Tour delle 20 Sezioni Chiave DICOM (1080p)</h4>
      <video controls loop muted playsinline style="width:100%;border:1px solid #263238;border-radius:6px;" src="videos/Video_DICOM_20_KeySlices_Tour_1080p.mp4"></video>
    </div>
    <div>
      <h4 style="color:#00E5FF;">Video MP4 — Sweep Continuo Serie Principale DICOM (1080p)</h4>
      <video controls loop muted playsinline style="width:100%;border:1px solid #263238;border-radius:6px;" src="videos/Video_DICOM_Continuous_Sweep_1080p.mp4"></video>
    </div>
  </div>
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:14px;">
    {''.join(cards)}
  </div>
</section>
<!-- DICOM_20_SET_END -->
"""
    if idx_path.exists():
        html = idx_path.read_text(encoding="utf-8", errors="replace")
        if "<!-- DICOM_20_SET_START -->" in html:
            pre = html.split("<!-- DICOM_20_SET_START -->")[0]
            post = html.split("<!-- DICOM_20_SET_END -->")[-1]
            html = pre + block + post
        elif "</body>" in html:
            html = html.replace("</body>", block + "\n</body>")
        else:
            html += block
        idx_path.write_text(html, encoding="utf-8")
    else:
        idx_path.write_text(f"<!DOCTYPE html><html><body style='background:#000;margin:0;'>{block}</body></html>", encoding="utf-8")


def main():
    records = scan_real_dicom_files()
    selected = select_20_diagnostic_slices(records)

    manifest = []
    for idx, item in enumerate(selected, start=1):
        fname = f"Slice_{idx:02d}_{item['category']}_Inst{item['instance']:04d}.png"
        fpath = OUT_DIR / fname
        frame = render_annotated_frame(item, idx, len(selected), zoom_factor=1.0, show_heatmap=True)
        frame.convert("RGB").save(str(fpath), format="PNG")
        manifest.append({
            "index": idx,
            "file": fname,
            "category": item["category"],
            "title_it": item["title_it"],
            "series": item["series"],
            "plane": item["plane"],
            "instance": item["instance"],
            "source_path": item["path"],
        })

    (OUT_DIR / "manifest_20_slices.json").write_text(
        json.dumps({"total_scanned": len(records), "selected_count": len(manifest), "slices": manifest}, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    print(f"[3/4] Salvate {len(manifest)} tavole PNG 1920x1080 in {OUT_DIR}")

    v1_path = VIDEOS_DIR / "Video_DICOM_20_KeySlices_Tour_1080p.mp4"
    w1 = open_mp4_writer(v1_path, fps=24, size=(1920, 1080))
    f_t = get_font(42, bold=True)
    f_s = get_font(22, bold=False)
    for _ in range(72):
        c = Image.new("RGBA", (1920, 1080), (0, 0, 0, 255))
        d = ImageDraw.Draw(c)
        d.text((130, 390), f"SELEZIONE DIAGNOSTICA DICOM ({len(selected)} SEZIONI SU {len(records)})", fill=(255, 255, 255, 255), font=f_t)
        d.text((130, 460), "Liquor (CSF) | Focolai | Emisfero Centrale Sinistro | Ipofisi | Ipotalamo | Naso/Seni", fill=(0, 229, 255, 255), font=f_s)
        w1.write(np.array(c.convert("RGB")))

    for idx, item in enumerate(selected, start=1):
        for sub_f in range(36):
            zf = 1.0 + 0.04 * (sub_f / 35.0)
            fr = render_annotated_frame(item, idx, len(selected), zoom_factor=zf, show_heatmap=True)
            w1.write(np.array(fr.convert("RGB")))
    w1.close()
    print("[4/4] Video MP4 20 Sezioni Chiave generato:", v1_path)

    by_series = {}
    for r in records:
        by_series.setdefault(r["series"], []).append(r)
    main_series_name = max(by_series.keys(), key=lambda k: len(by_series[k]))
    sweep_list = sorted(by_series[main_series_name], key=lambda r: r["instance"])
    if len(sweep_list) > 240:
        step_idx = np.linspace(0, len(sweep_list) - 1, 240, dtype=int)
        sweep_list = [sweep_list[i] for i in step_idx]

    v2_path = VIDEOS_DIR / "Video_DICOM_Continuous_Sweep_1080p.mp4"
    w2 = open_mp4_writer(v2_path, fps=24, size=(1920, 1080))
    for i, item in enumerate(sweep_list, start=1):
        prog = i / max(len(sweep_list), 1)
        dyn = dict(item)
        if prog < 0.25:
            dyn["category"] = "NASO_IPOFISI_BASE"
            dyn["title_it"] = "Base Cranica, Seni Nasali & Regione Sellare/Ipofisaria"
            dyn["color"] = (255, 179, 0, 255)
            dyn["rel_target"] = (0.50, 0.62)
        elif prog < 0.55:
            dyn["category"] = "IPOTALAMO_LIQUOR"
            dyn["title_it"] = "Ipotalamo, III Ventricolo & Dinamica Liquorale (CSF)"
            dyn["color"] = (0, 229, 255, 255)
            dyn["rel_target"] = (0.50, 0.48)
        else:
            dyn["category"] = "EMISFERO_SX_FOCOLAI"
            dyn["title_it"] = "Emisfero Centrale Sinistro & Focolai Sostanza Bianca"
            dyn["color"] = (255, 23, 68, 255)
            dyn["rel_target"] = (0.64, 0.42)
        fr = render_annotated_frame(dyn, i, len(sweep_list), zoom_factor=1.0, show_heatmap=True)
        w2.write(np.array(fr.convert("RGB")))
    w2.close()
    update_index_gallery(manifest, len(records))
    print("[COMPLETATO] Set 20 immagini PNG + 2 video MP4 1080p pronti!")


if __name__ == "__main__":
    main()
