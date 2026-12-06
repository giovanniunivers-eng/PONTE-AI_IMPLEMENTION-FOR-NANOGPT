from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib, json, os, urllib.request, zipfile

@dataclass(frozen=True)
class AssetSpec:
    asset_id: str
    version: str
    url: str
    license: str
    bundled: bool
    notes: str = ""

OFFICIAL_ASSETS = {
    "vivaplus-2.0.1": AssetSpec(
        asset_id="vivaplus-2.0.1",
        version="2.0.1",
        url="https://zenodo.org/records/15482401/files/vivaplus-v2.0.1.zip?download=1",
        license="GNU LGPL v3",
        bundled=False,
        notes="Official stable VIVA+ release qualified for Euro NCAP CP550; standing 50M is part of the release.",
    ),
    "febio-source": AssetSpec(
        asset_id="febio-source",
        version="4.x-current-lock-required",
        url="https://github.com/febiosoftware/FEBio",
        license="MIT (source); binary distribution has separate terms",
        bundled=False,
        notes="Source reference only. Lock exact commit/release locally before use.",
    ),
}

def sha256_file(path: Path) -> str:
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def asset_plan() -> dict:
    return {k:asdict(v) for k,v in OFFICIAL_ASSETS.items()}

def download_asset(asset_id: str, destination: Path, *, allow_network: bool=False) -> dict:
    if asset_id not in OFFICIAL_ASSETS:
        raise KeyError(asset_id)
    spec=OFFICIAL_ASSETS[asset_id]
    destination=Path(destination)
    info={"asset":asdict(spec),"destination":str(destination),"network_allowed":allow_network}
    if not allow_network:
        info["status"]="DRY_RUN"
        return info
    destination.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(spec.url, destination)
    info.update({"status":"DOWNLOADED","sha256":sha256_file(destination),"bytes":destination.stat().st_size})
    return info

def safe_extract_zip(archive: Path, out_dir: Path) -> list[str]:
    archive=Path(archive); out_dir=Path(out_dir); out_dir.mkdir(parents=True,exist_ok=True)
    extracted=[]
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            target=(out_dir/member.filename).resolve()
            if not str(target).startswith(str(out_dir.resolve())+os.sep) and target != out_dir.resolve():
                raise RuntimeError(f"unsafe zip path: {member.filename}")
        z.extractall(out_dir)
        extracted=[m.filename for m in z.infolist()]
    return extracted

def build_lock_record(asset_id: str, archive: Path | None=None, root_path: Path | None=None) -> dict:
    spec=OFFICIAL_ASSETS[asset_id]
    rec={"asset":asdict(spec),"status":"LOCK_CANDIDATE"}
    if archive and Path(archive).exists():
        p=Path(archive); rec["archive"]={"path":str(p),"sha256":sha256_file(p),"bytes":p.stat().st_size}
    if root_path and Path(root_path).exists():
        rp=Path(root_path)
        files=[]
        for p in sorted(rp.rglob('*')):
            if p.is_file():
                files.append({"path":p.relative_to(rp).as_posix(),"sha256":sha256_file(p),"bytes":p.stat().st_size})
        rec["root"]={"path":str(rp),"file_count":len(files),"files":files}
    return rec
