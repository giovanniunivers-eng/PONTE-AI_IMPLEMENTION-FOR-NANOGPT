from __future__ import annotations
from pathlib import Path
import re, json
from .assets import sha256_file

MAIN_KEY_CANDIDATES=(
    "model/50M-standing/vivaplus-50M-standing.key",
    "model/50M-standing/vivaplus-50M.key",
)
OUTPUT_FILE_NAMES=(
    "vivaplus-90-outputs-nodes.k",
    "vivaplus-91-output-settings.k",
    "vivaplus-92-outputs-elements.k",
)
POSTPROCESS_HINTS=("00_vivaplus_IDs.def","10_head.def","91_kinematics.def")

_INCLUDE_RE=re.compile(r"^\s*\*INCLUDE(?:_PATH)?\s*$",re.I)


def find_main_key(root: Path) -> Path | None:
    root=Path(root)
    for rel in MAIN_KEY_CANDIDATES:
        p=root/rel
        if p.exists(): return p
    matches=sorted(root.rglob('vivaplus-50M-standing.key'))
    return matches[0] if matches else None

def find_named_files(root: Path, names) -> dict[str,list[str]]:
    root=Path(root); out={}
    for name in names:
        out[name]=[p.relative_to(root).as_posix() for p in sorted(root.rglob(name))]
    return out

def keyword_counts(path: Path) -> dict[str,int]:
    counts={}
    try:
        text=Path(path).read_text(encoding='utf-8',errors='ignore')
    except Exception:
        return counts
    for line in text.splitlines():
        s=line.strip()
        if s.startswith('*'):
            k=s.split()[0].upper()
            counts[k]=counts.get(k,0)+1
    return counts

def scan_text_hits(root: Path, patterns: list[str], suffixes=('.key','.k','.def','.json','.txt')) -> dict[str,list[dict]]:
    root=Path(root); rx=[re.compile(p,re.I) for p in patterns]; result={p:[] for p in patterns}
    for f in root.rglob('*'):
        if not f.is_file() or f.suffix.lower() not in suffixes: continue
        try: lines=f.read_text(encoding='utf-8',errors='ignore').splitlines()
        except Exception: continue
        for i,line in enumerate(lines,1):
            for p,r in zip(patterns,rx):
                if r.search(line):
                    result[p].append({"file":f.relative_to(root).as_posix(),"line":i,"text":line[:300]})
    return result

def inspect_vivaplus(root: Path) -> dict:
    root=Path(root)
    main=find_main_key(root)
    named=find_named_files(root, OUTPUT_FILE_NAMES+POSTPROCESS_HINTS)
    report={
        "root":str(root),
        "exists":root.exists(),
        "main_key": main.relative_to(root).as_posix() if main else None,
        "main_key_sha256": sha256_file(main) if main else None,
        "named_files":named,
        "main_keyword_counts":keyword_counts(main) if main else {},
        "text_hits":scan_text_hits(root,[r'HE-Head-CoG-Local',r'Head.CoG',r'seatbelt accelerometer',r'head cg',r'head skin',r'face',r'mandible']),
    }
    report["ready_for_mapping"] = bool(main and named.get('vivaplus-90-outputs-nodes.k') and named.get('00_vivaplus_IDs.def'))
    return report

def write_inspection(root: Path, out: Path) -> dict:
    r=inspect_vivaplus(root); Path(out).parent.mkdir(parents=True,exist_ok=True); Path(out).write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8'); return r
