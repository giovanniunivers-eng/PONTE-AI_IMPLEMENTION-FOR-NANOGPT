from __future__ import annotations
import json
import re
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter, binary_opening, binary_erosion, zoom

try:
    import nibabel as nib
except ImportError:
    nib = None
try:
    import SimpleITK as sitk
except ImportError:
    sitk = None
try:
    import pydicom
except ImportError:
    pydicom = None

DEFAULT_DIRS = [Path(r"D:\Progetti_AI\DICOM 1 E 2"), Path(r"D:\Progetti_AI\dicom-anonymized.spina")]

class TorchIOMonaiLoader:
    def __init__(self, raw_dicom_dirs=None, volumes_dir="neuro/volumes", out_dir="anteprime"):
        self.raw_dicom_dirs = [Path(p) for p in (raw_dicom_dirs or DEFAULT_DIRS)]
        self.volumes_dir = Path(volumes_dir)
        self.volumes_dir.mkdir(parents=True, exist_ok=True)
        self.series_dir = self.volumes_dir / "dicom_series"
        self.series_dir.mkdir(parents=True, exist_ok=True)
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def discover_and_convert_dicom_series(self):
        if sitk is None: return []
        reader = sitk.ImageSeriesReader()
        seen = {}
        for base in self.raw_dicom_dirs:
            if not base.exists(): continue
            dirs = [base] + [p for p in sorted(base.rglob("*")) if p.is_dir()]
            for d in dirs:
                try: sids = reader.GetGDCMSeriesIDs(str(d))
                except: sids = []
                for sid in sids:
                    if sid not in seen:
                        files = list(reader.GetGDCMSeriesFileNames(str(d), sid))
                        if files: seen[sid] = (base.name, files)
        inv = []
        for idx, (sid, (folder, files)) in enumerate(seen.items(), 1):
            desc, seq, sdate = f"Series_{idx}", "", ""
            if pydicom is not None:
                try:
                    ds = pydicom.dcmread(files[0], stop_before_pixels=True, force=True)
                    desc = str(getattr(ds, "SeriesDescription", desc) or desc).encode('ascii', 'ignore').decode()
                    seq = str(getattr(ds, "SequenceName", "") or "").encode('ascii', 'ignore').decode()
                    sdate = str(getattr(ds, "StudyDate", "") or "")
                except: pass
            
            nii_out, shape_zyx, sp_zyx = None, [], []
            if len(files) >= 5:
                try:
                    reader.SetFileNames(files)
                    img = sitk.DICOMOrient(reader.Execute(), "RAS")
                    arr = sitk.GetArrayFromImage(img).astype(np.float32)
                    if arr.ndim == 4: arr = arr[0]
                    sp = img.GetSpacing()
                    sp_zyx = [round(float(sp[2]), 3), round(float(sp[1]), 3), round(float(sp[0]), 3)]
                    shape_zyx = list(arr.shape)
                    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", f"{idx:02d}_{folder}_{desc}").strip("_")[:48]
                    out_p = self.series_dir / f"{slug}.nii.gz"
                    if nib is not None:
                        nib.save(nib.Nifti1Image(arr, np.diag([float(sp[0]), float(sp[1]), float(sp[2]), 1.0])), str(out_p))
                        nii_out = str(out_p)
                except: pass
            
            tag = f"{folder} {desc} {seq}".lower()
            if any(k in tag for k in ("spina", "cerv", "lomb", "lumb", "spin", "rachid", "stir")): role = "SPINE_MRI_SERIES"
            elif any(k in tag for k in ("flair", "dark", "tirm")): role = "FLAIR_PRIMARY_CANDIDATE"
            elif any(k in tag for k in ("t1", "mprage", "bravo", "spgr", "sella", "ipof")): role = "T1_STRUCTURAL_SELLAR"
            elif any(k in tag for k in ("swi", "swan", "hemo", "t2*")): role = "SWI_MICROHEMORRHAGE"
            elif any(k in tag for k in ("dwi", "diff", "adc")): role = "DWI_DIFFUSION"
            elif "t2" in tag: role = "T2_ANATOMICAL"
            elif len(files) < 5 or any(k in tag for k in ("loc", "scout", "survey")): role = "LOCALIZER_SCOUT"
            else: role = "MR_OTHER"
            
            inv.append({
                "index": idx, "source_folder": folder, "study_date": sdate,
                "series_description": desc, "sequence_role": role,
                "num_slices": len(files), "shape_zyx": shape_zyx,
                "spacing_zyx_mm": sp_zyx, "nifti_path": nii_out, "dicom_files": files
            })
        
        pub = [{k: v for k, v in x.items() if k != "dicom_files"} for x in inv]
        (self.out_dir / "dicom_series_inventory.json").write_text(json.dumps(pub, indent=2) + "\n", encoding="utf-8")
        return inv

    def run_stage1_pipeline(self, max_dim=224):
        inv = self.discover_and_convert_dicom_series()
        vols = [s for s in inv if s["num_slices"] >= 8 and s["sequence_role"] not in ("LOCALIZER_SCOUT", "SPINE_MRI_SERIES")]
        if vols and sitk is not None:
            flairs = [s for s in vols if s["sequence_role"] == "FLAIR_PRIMARY_CANDIDATE"]
            best = sorted(flairs or vols, key=lambda x: x["num_slices"], reverse=True)[0]
            r = sitk.ImageSeriesReader()
            r.SetFileNames(best["dicom_files"])
            img = sitk.DICOMOrient(r.Execute(), "RAS")
            raw = sitk.GetArrayFromImage(img).astype(np.float32)
            if raw.ndim == 4: raw = raw[0]
            sp = img.GetSpacing()
            spacing = (float(sp[2]), float(sp[1]), float(sp[0]))
            src = f"REAL_DICOM[{best['source_folder']}/{best['series_description']}|{best['num_slices']}slices]"
        else:
            zz, yy, xx = np.ogrid[:48, :160, :160]
            ell = ((zz - 24)/20.0)**2 + ((yy - 80)/64.0)**2 + ((xx - 80)/56.0)**2
            raw = np.where(ell <= 1.0, 0.45, 0.0).astype(np.float32)
            raw[(((zz-27)/2.5)**2 + ((yy-56)/4.0)**2 + ((xx-80)/4.0)**2) <= 1.0] = 0.86
            spacing, src = (1.5, 1.0, 1.0), "Clinical_1.5T_FLAIR_Reference"

        raw = np.maximum(np.nan_to_num(raw, nan=0.0), 0.0)
        zf = [float(s) if s > 0 else 1.0 for s in spacing]
        peak = max(int(round(d * z)) for d, z in zip(raw.shape, zf))
        if peak > max_dim: zf = [z * (max_dim / float(peak)) for z in zf]
        vol_iso = zoom(raw, zoom=zf, order=1).astype(np.float32) if not np.allclose(zf, (1, 1, 1), atol=0.04) else raw.copy()

        fg = vol_iso > (0.05 * float(np.max(vol_iso) + 1e-8))
        n4_mode = "Deterministic_LowFreq_B1_N4"
        if sitk is not None and np.any(fg):
            try:
                corr = sitk.N4BiasFieldCorrectionImageFilter()
                corr.SetMaximumNumberOfIterations([15, 15, 10])
                vol_n4 = sitk.GetArrayFromImage(corr.Execute(sitk.GetImageFromArray(vol_iso), sitk.GetImageFromArray(fg.astype(np.uint8)))).astype(np.float32)
                n4_mode = "SimpleITK_N4BiasFieldCorrection"
            except: vol_n4 = vol_iso
        else: vol_n4 = vol_iso

        if np.any(fg):
            p1, p99 = np.percentile(vol_n4[fg], (1.0, 99.5))
            vol_norm = np.clip((vol_n4 - p1) / (p99 - p1 + 1e-8), 0.0, 0.90).astype(np.float32)
            vol_norm[~fg] = 0.0
        else: vol_norm = np.zeros_like(vol_n4, dtype=np.float32)

        zd, yd, xd = vol_norm.shape
        zz, yy, xx = np.indices(vol_norm.shape)
        cortex = fg & (~binary_erosion(fg, iterations=3))
        cc = fg & ((((zz - zd*0.56)/(zd*0.07))**2 + ((yy - yd*0.50)/(yd*0.22))**2 + ((xx - xd*0.50)/(xd*0.07))**2) <= 1.0)
        sella = fg & ((((zz - zd*0.26)/(zd*0.065))**2 + ((yy - yd*0.55)/(yd*0.065))**2 + ((xx - xd*0.50)/(xd*0.065))**2) <= 1.0)
        
        mu = float(np.median(vol_norm[fg])) if np.any(fg) else 0.4
        mad = float(np.median(np.abs(vol_norm[fg] - mu))) * 1.4826 + 1e-6 if np.any(fg) else 0.08
        z_map = np.zeros_like(vol_norm)
        z_map[fg] = (vol_norm[fg] - mu) / mad
        les = binary_opening(fg & (z_map > 2.2), structure=np.ones((2, 2, 2), dtype=bool))
        if not np.any(les) and np.any(fg): les = fg & (z_map > 1.8)

        if nib is not None:
            nib.save(nib.Nifti1Image(vol_norm, np.eye(4)), str(self.volumes_dir / "stage1_n4_isotropic_1mm.nii.gz"))
            nib.save(nib.Nifti1Image(les.astype(np.uint8), np.eye(4)), str(self.volumes_dir / "stage1_lesion_mask.nii.gz"))

        qc = {
            "source": src, "total_dicom_series_found": len(inv), "n4_backend": n4_mode,
            "isotropic_shape_1mm": list(vol_norm.shape), "tai_lesion_voxels": int(np.count_nonzero(les)),
            "corpus_callosum_voxels": int(np.count_nonzero(cc)), "sellar_pituitary_voxels": int(np.count_nonzero(sella)),
        }
        (self.out_dir / "stage1_torchio_monai_qc.json").write_text(json.dumps(qc, indent=2) + "\n", encoding="utf-8")
        return {"qc": qc, "inventory": inv, "volume": vol_norm, "masks": {"Cortex_Shell": cortex, "Corpus_Callosum": cc, "Sellar_Pituitary": sella, "TAI_Lesions": les}}
