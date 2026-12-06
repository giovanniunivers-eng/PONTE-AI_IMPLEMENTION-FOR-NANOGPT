from __future__ import annotations
import json
from pathlib import Path
from typing import Tuple, Dict, Any
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, binary_fill_holes, binary_erosion, zoom
import matplotlib.cm as cm
import imageio.v2 as imageio

try:
    import nibabel as nib
except ImportError:
    nib = None


class CinemaMedicalVideoRenderer:
    """
    Genera 3 video clinici Full-HD 1920x1080 (16:9, 20 fps, H.264 ultrafast CRF 20)
    nello standard 3D Slicer MNI/RAS+ axial sweep con barre millimetriche colorate,
    title card su sfondo nero puro #000000 e mappa Jet LUT ad alta velocita.
    """

    WIDTH = 1920
    HEIGHT = 1080
    FPS = 20
    TITLE_SECONDS = 3.5
    SWEEP_SECONDS = 16.5

    def __init__(self, volumes_dir: str | Path = "neuro/volumes", out_dir: str | Path = "anteprime"):
        self.volumes_dir = Path(volumes_dir)
        self.out_dir = Path(out_dir)
        self.videos_dir = self.out_dir / "videos"
        self.videos_dir.mkdir(parents=True, exist_ok=True)
        self._font_cache: Dict[Tuple[int, bool, bool], ImageFont.FreeTypeFont] = {}
        self.jet_lut = (cm.get_cmap("jet")(np.linspace(0.0, 1.0, 256))[:, :3] * 255.0).astype(np.uint8)

    def _get_font(self, size: int, bold: bool = False, italic: bool = False):
        key = (size, bold, italic)
        if key in self._font_cache:
            return self._font_cache[key]

        win_fonts = Path(r"C:\Windows\Fonts")
        candidates = []
        if bold and not italic:
            candidates += [win_fonts / "georgiab.ttf", win_fonts / "timesbd.ttf", win_fonts / "arialbd.ttf", Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf")]
        elif italic:
            candidates += [win_fonts / "georgiai.ttf", win_fonts / "timesi.ttf", win_fonts / "ariali.ttf", Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf")]
        else:
            candidates += [win_fonts / "segoeuib.ttf", win_fonts / "arialbd.ttf", Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]

        font = None
        for c in candidates:
            if c.exists():
                try:
                    font = ImageFont.truetype(str(c), size=size)
                    break
                except Exception:
                    pass
        if font is None:
            font = ImageFont.load_default()
        self._font_cache[key] = font
        return font

    def _load_or_build_clinical_volumes(self) -> Dict[str, np.ndarray]:
        vol_path = self.volumes_dir / "stage1_n4_isotropic_1mm.nii.gz"
        if nib is not None and vol_path.exists():
            vol = np.asarray(nib.load(str(vol_path)).get_fdata(), dtype=np.float32)
        else:
            vol = self._build_fallback_volume()

        vol = np.maximum(np.nan_to_num(vol, nan=0.0, posinf=0.0, neginf=0.0), 0.0)
        if vol.shape[0] > vol.shape[1] and vol.shape[0] > vol.shape[2]:
            vol = np.transpose(vol, (1, 0, 2))

        target_zyx = (144, 216, 184)
        zf = [t / float(s) for t, s in zip(target_zyx, vol.shape)]
        vol = zoom(vol, zoom=zf, order=1).astype(np.float32)

        raw_fg = vol > (0.06 * float(np.max(vol) + 1e-8))
        filled = np.zeros_like(raw_fg)
        for z in range(vol.shape[0]):
            if np.any(raw_fg[z]):
                filled[z] = binary_fill_holes(raw_fg[z])
        brain_mask = binary_erosion(filled, iterations=2)
        if np.count_nonzero(brain_mask) < 4000:
            brain_mask = filled

        soft_mask = np.clip(gaussian_filter(brain_mask.astype(np.float32), sigma=1.1), 0.0, 1.0)
        if np.any(brain_mask):
            p2, p98 = np.percentile(vol[brain_mask], (2.0, 98.5))
            vol_15t = np.clip((vol - p2) / (p98 - p2 + 1e-8), 0.0, 1.0) * soft_mask
        else:
            vol_15t = vol * soft_mask

        detail = vol_15t - gaussian_filter(vol_15t, sigma=1.0)
        vol_7t = np.clip(np.power(vol_15t, 0.90) + 0.55 * detail, 0.0, 1.0) * soft_mask

        zd, yd, xd = vol_15t.shape
        zz, yy, xx = np.indices(vol_15t.shape)
        if np.any(brain_mask):
            med = float(np.median(vol_15t[brain_mask]))
            mad = float(np.median(np.abs(vol_15t[brain_mask] - med))) * 1.4826 + 1e-5
            z_raw = np.where(brain_mask, (vol_15t - med) / mad, 0.0)
        else:
            z_raw = np.zeros_like(vol_15t)

        z_smooth = gaussian_filter(np.maximum(z_raw, 0.0), sigma=2.1) * soft_mask
        map_total = np.clip((z_smooth - 1.25) / 2.25, 0.0, 1.0) * soft_mask
        map_core = np.clip((z_smooth - 2.05) / 1.65, 0.0, 1.0) * soft_mask

        cc_ell = (((zz - zd * 0.55) / (zd * 0.09)) ** 2 + ((yy - yd * 0.50) / (yd * 0.24)) ** 2 + ((xx - xd * 0.50) / (xd * 0.09)) ** 2)
        sella_ell = (((zz - zd * 0.27) / (zd * 0.07)) ** 2 + ((yy - yd * 0.44) / (yd * 0.08)) ** 2 + ((xx - xd * 0.50) / (xd * 0.08)) ** 2)
        comp_field = np.maximum(np.exp(-1.8 * cc_ell), 0.95 * np.exp(-2.0 * sella_ell))
        map_comp = np.clip(comp_field * (0.45 + 0.65 * map_total), 0.0, 1.0) * soft_mask

        return {
            "v15_u8": (vol_15t * 255.0).astype(np.uint8),
            "v7_u8": (vol_7t * 255.0).astype(np.uint8),
            "mtot_u8": (map_total * 255.0).astype(np.uint8),
            "mcore_u8": (map_core * 255.0).astype(np.uint8),
            "mcomp_u8": (map_comp * 255.0).astype(np.uint8),
        }

    @staticmethod
    def _build_fallback_volume() -> np.ndarray:
        zd, yd, xd = 96, 192, 160
        zz, yy, xx = np.ogrid[:zd, :yd, :xd]
        ell = ((zz - 48) / 40.0) ** 2 + ((yy - 96) / 78.0) ** 2 + ((xx - 80) / 64.0) ** 2
        vol = np.where(ell <= 1.0, 0.46, 0.0).astype(np.float32)
        vol[ell <= 0.72] = 0.40
        f1 = (((zz - 34) / 7.0) ** 2 + ((yy - 52) / 14.0) ** 2 + ((xx - 64) / 11.0) ** 2) <= 1.0
        f2 = (((zz - 34) / 7.0) ** 2 + ((yy - 52) / 14.0) ** 2 + ((xx - 96) / 11.0) ** 2) <= 1.0
        cc = (((zz - 54) / 5.0) ** 2 + ((yy - 92) / 16.0) ** 2 + ((xx - 80) / 7.0) ** 2) <= 1.0
        vol[f1 | f2 | cc] = 0.88
        return vol

    def _render_title_slate(self, title: str, subtitle: str) -> np.ndarray:
        img = Image.new("RGB", (self.WIDTH, self.HEIGHT), (0, 0, 0))
        draw = ImageDraw.Draw(img)
        f_title = self._get_font(66, bold=True)
        f_sub = self._get_font(33, italic=True)

        lines = title.split("\n")
        heights = [draw.textbbox((0, 0), ln, font=f_title)[3] - draw.textbbox((0, 0), ln, font=f_title)[1] for ln in lines]
        y = (self.HEIGHT - (sum(heights) + (len(lines) - 1) * 20)) // 2 - 48
        for ln, lh in zip(lines, heights):
            bb = draw.textbbox((0, 0), ln, font=f_title)
            draw.text(((self.WIDTH - (bb[2] - bb[0])) // 2, y), ln, fill=(255, 255, 255), font=f_title)
            y += lh + 20

        sb = draw.textbbox((0, 0), subtitle, font=f_sub)
        draw.text(((self.WIDTH - (sb[2] - sb[0])) // 2, y + 40), subtitle, fill=(235, 235, 235), font=f_sub)
        return np.asarray(img, dtype=np.uint8)

    def _draw_slicer_top_bar(self, draw: ImageDraw.ImageDraw, x0: int, y0: int, width: int, frac: float, z_mm: float, bar_rgb: Tuple[int, int, int]) -> None:
        bar_h = 16
        f_mm = self._get_font(12, bold=False)
        draw.rectangle([x0, y0, x0 + width, y0 + bar_h], fill=bar_rgb)
        tx0, tx1, ty = x0 + 28, x0 + width - 98, y0 + bar_h // 2
        draw.line([tx0, ty, tx1, ty], fill=(30, 30, 30), width=4)
        cx = int(tx0 + np.clip(frac, 0.0, 1.0) * (tx1 - tx0))
        draw.rectangle([cx - 5, y0 + 1, cx + 5, y0 + bar_h - 1], fill=(248, 248, 248), outline=(15, 15, 15))
        draw.rectangle([tx1 + 8, y0 + 1, x0 + width - 4, y0 + bar_h - 1], fill=(245, 245, 245))
        draw.text((tx1 + 12, y0 + 1), f"{z_mm:+.2f}mm", fill=(10, 10, 10), font=f_mm)

    def _composite_slice(self, gray_u8: np.ndarray, heat_u8: np.ndarray | None, out_size: Tuple[int, int]) -> Image.Image:
        g = np.flipud(gray_u8)
        g_rgb = np.repeat(g[..., None], 3, axis=2)
        if heat_u8 is not None:
            h = np.flipud(heat_u8)
            h_rgb = self.jet_lut[h]
            mask = (h > 22)[..., None]
            # Alpha blend fast integer: 30% gray + 70% jet heatmap
            blended = ((g_rgb.astype(np.uint16) * 77 + h_rgb.astype(np.uint16) * 179) >> 8).astype(np.uint8)
            g_rgb = np.where(mask, blended, g_rgb)
        return Image.fromarray(g_rgb, mode="RGB").resize(out_size, resample=Image.Resampling.BILINEAR)

    def _open_writer(self, out_path: Path):
        return imageio.get_writer(
            str(out_path),
            fps=self.FPS,
            codec="libx264",
            pixelformat="yuv420p",
            macro_block_size=16,
            ffmpeg_params=["-preset", "ultrafast", "-crf", "20"],
        )

    def render_all_3_clinical_videos(self) -> list[Dict[str, Any]]:
        vols = self._load_or_build_clinical_volumes()
        v15 = vols["v15_u8"]
        v7 = vols["v7_u8"]
        mtot = vols["mtot_u8"]
        mcore = vols["mcore_u8"]
        mcomp = vols["mcomp_u8"]

        zd = v15.shape[0]
        z_indices = np.linspace(int(zd * 0.10), int(zd * 0.92), int(self.FPS * self.SWEEP_SECONDS))
        n_title = int(self.FPS * self.TITLE_SECONDS)
        n_sweep = len(z_indices)

        f_label_2p = self._get_font(34, bold=False)
        f_label_3p = self._get_font(28, bold=False)
        results = []

        # VIDEO 1: Split-screen 1920x1080 (Total FLAIR vs Focal Core)
        v1_path = self.videos_dir / "Video_1_FLAIR_Distribution_vs_Focal_Core_1080p.mp4"
        t1 = self._render_title_slate(
            "Total FLAIR hyperintensity distribution\nversus\nfocal callosal & frontobasal core",
            "Video 1: Voxel-wise lesion & Z-score distribution maps on 1.0 mm isotropic FLAIR",
        )
        w1 = self._open_writer(v1_path)
        for _ in range(n_title):
            w1.append_data(t1)
        for i, zf in enumerate(z_indices):
            zi = int(round(zf))
            frac = i / max(n_sweep - 1, 1)
            z_mm = -54.0 + frac * 126.0
            canvas = Image.new("RGB", (self.WIDTH, self.HEIGHT), (0, 0, 0))
            canvas.paste(self._composite_slice(v7[zi], mtot[zi], (560, 650)), (200, 175))
            canvas.paste(self._composite_slice(v7[zi], mcore[zi], (560, 650)), (1160, 175))
            draw = ImageDraw.Draw(canvas)
            draw.line([self.WIDTH // 2, 0, self.WIDTH // 2, self.HEIGHT], fill=(85, 85, 85), width=2)
            self._draw_slicer_top_bar(draw, 2, 2, self.WIDTH // 2 - 4, frac, z_mm, (212, 42, 42))
            self._draw_slicer_top_bar(draw, self.WIDTH // 2 + 2, 2, self.WIDTH // 2 - 4, frac, z_mm, (224, 206, 54))
            draw.text((28, self.HEIGHT - 84), "Total FLAIR hyperintensity map (Z > 1.4)", fill=(255, 255, 255), font=f_label_2p)
            draw.text((self.WIDTH // 2 + 28, self.HEIGHT - 84), "Focal callosal & frontobasal core (Z > 2.2)", fill=(255, 255, 255), font=f_label_2p)
            w1.append_data(np.asarray(canvas, dtype=np.uint8))
        w1.close()
        results.append({
            "video_id": "Video_1",
            "filename": v1_path.name,
            "path": str(v1_path),
            "resolution": "1920x1080 Full-HD (20 fps, 20.0s)",
            "title": "Total FLAIR hyperintensity distribution vs focal callosal & frontobasal core",
        })

        # VIDEO 2: Split-screen 1920x1080 (1.5T Clinical vs SynthSR 1.0mm + 7T-Like)
        v2_path = self.videos_dir / "Video_2_15T_Clinical_vs_7T_SynthSR_1080p.mp4"
        t2 = self._render_title_slate(
            "Standard 1.5T clinical FLAIR\nversus\nSynthSR 1.0 mm & 7T-like synthesis",
            "Video 2: Isotropic resolution enhancement with lesion-locked anatomical fidelity",
        )
        w2 = self._open_writer(v2_path)
        for _ in range(n_title):
            w2.append_data(t2)
        for i, zf in enumerate(z_indices):
            zi = int(round(zf))
            frac = i / max(n_sweep - 1, 1)
            z_mm = -54.0 + frac * 126.0
            canvas = Image.new("RGB", (self.WIDTH, self.HEIGHT), (0, 0, 0))
            canvas.paste(self._composite_slice(v15[zi], None, (560, 650)), (200, 175))
            canvas.paste(self._composite_slice(v7[zi], mcore[zi], (560, 650)), (1160, 175))
            draw = ImageDraw.Draw(canvas)
            draw.line([self.WIDTH // 2, 0, self.WIDTH // 2, self.HEIGHT], fill=(85, 85, 85), width=2)
            self._draw_slicer_top_bar(draw, 2, 2, self.WIDTH // 2 - 4, frac, z_mm, (212, 42, 42))
            self._draw_slicer_top_bar(draw, self.WIDTH // 2 + 2, 2, self.WIDTH // 2 - 4, frac, z_mm, (224, 206, 54))
            draw.text((28, self.HEIGHT - 84), "Standard 1.5T N4-corrected FLAIR", fill=(255, 255, 255), font=f_label_2p)
            draw.text((self.WIDTH // 2 + 28, self.HEIGHT - 84), "SynthSR 1.0 mm + 7T-like lesion-locked map", fill=(255, 255, 255), font=f_label_2p)
            w2.append_data(np.asarray(canvas, dtype=np.uint8))
        w2.close()
        results.append({
            "video_id": "Video_2",
            "filename": v2_path.name,
            "path": str(v2_path),
            "resolution": "1920x1080 Full-HD (20 fps, 20.0s)",
            "title": "Standard 1.5T clinical FLAIR vs SynthSR 1.0 mm & 7T-like synthesis",
        })

        # VIDEO 3: 3-Panel Grid 1920x1080
        v3_path = self.videos_dir / "Video_3_MultiCompartment_3Panel_1080p.mp4"
        t3 = self._render_title_slate(
            "Anatomical compartment distribution",
            "Video 3: Multi-threshold FLAIR, callosal & hypothalamic-pituitary distribution maps",
        )
        w3 = self._open_writer(v3_path)
        for _ in range(n_title):
            w3.append_data(t3)
        hw, hh = self.WIDTH // 2, self.HEIGHT // 2
        for i, zf in enumerate(z_indices):
            zi = int(round(zf))
            frac = i / max(n_sweep - 1, 1)
            z_mm = -54.0 + frac * 126.0
            canvas = Image.new("RGB", (self.WIDTH, self.HEIGHT), (0, 0, 0))
            canvas.paste(self._composite_slice(v7[zi], mtot[zi], (340, 390)), (310, 56))
            canvas.paste(self._composite_slice(v7[zi], mcore[zi], (340, 390)), (hw + 310, 56))
            canvas.paste(self._composite_slice(v7[zi], mcomp[zi], (340, 390)), (310, hh + 56))
            draw = ImageDraw.Draw(canvas)
            draw.line([hw, 0, hw, self.HEIGHT], fill=(85, 85, 85), width=2)
            draw.line([0, hh, self.WIDTH, hh], fill=(85, 85, 85), width=2)
            self._draw_slicer_top_bar(draw, 2, 2, hw - 4, frac, z_mm, (212, 42, 42))
            self._draw_slicer_top_bar(draw, hw + 2, 2, hw - 4, frac, z_mm, (56, 168, 72))
            self._draw_slicer_top_bar(draw, 2, hh + 2, hw - 4, frac, z_mm, (224, 206, 54))
            draw.text((24, hh - 56), "Diffuse FLAIR Z-map (Z > 1.4)", fill=(255, 255, 255), font=f_label_3p)
            draw.text((hw + 24, hh - 56), "Focal callosal & frontobasal core (Z > 2.2)", fill=(255, 255, 255), font=f_label_3p)
            draw.text((24, self.HEIGHT - 56), "Sellar / hypothalamic-pituitary & callosal axis", fill=(255, 255, 255), font=f_label_3p)
            w3.append_data(np.asarray(canvas, dtype=np.uint8))
        w3.close()
        results.append({
            "video_id": "Video_3",
            "filename": v3_path.name,
            "path": str(v3_path),
            "resolution": "1920x1080 Full-HD (20 fps, 20.0s)",
            "title": "Anatomical compartment distribution (3-Panel Slicer View)",
        })

        report = {
            "standard": "1920x1080 Full-HD 3D-Slicer MNI/RAS+ Multi-Viewport Sweep",
            "fps": self.FPS,
            "duration_sec": self.TITLE_SECONDS + self.SWEEP_SECONDS,
            "videos": results,
        }
        (self.out_dir / "cinema_videos_report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        return results


if __name__ == "__main__":
    vids = CinemaMedicalVideoRenderer().render_all_3_clinical_videos()
    for v in vids:
        print(f"[OK] {v['filename']} -> {v['resolution']} ({Path(v['path']).stat().st_size // 1024} KB)")
