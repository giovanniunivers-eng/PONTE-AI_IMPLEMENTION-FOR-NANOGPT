"""Pubblica la copia locale dei componenti e dei comandi gia collaudati."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

root = Path(__file__).resolve().parent
desktop = Path(sys.argv[1]).resolve(strict=True)
kit = desktop / "Ripristino"
kit.mkdir(exist_ok=True)
files = [(p, "programma/" + p.relative_to(root).as_posix()) for p in root.rglob("*")
         if p.is_file() and not {"stato-locale", "__pycache__"}.intersection(p.relative_to(root).parts)]
files += [(p, "desktop/" + p.relative_to(desktop).as_posix()) for p in desktop.rglob("*")
          if p.is_file() and p.suffix.lower() in {".exe",".cmd",".ps1",".md",".txt"}
          and p.name != "Rapporto per assistenza.txt"]
files.append((root.parent / "ponte-locale.json","config/ponte-locale.json"))
index = []
with tempfile.NamedTemporaryFile(dir=kit, delete=False) as f:
    tmp = Path(f.name)
try:
    with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED,compresslevel=3) as archive:
        for file, name in sorted(files):
            data = file.read_bytes()
            archive.writestr(name,data)
            index.append(dict(path=name,sha256=hashlib.sha256(data).hexdigest()))
        archive.writestr("indice.json",json.dumps(index))
    digest = hashlib.file_digest(tmp.open("rb"),"sha256").hexdigest()
    os.replace(tmp,kit/"Versione verificata.zip")
    (kit/"Versione verificata.sha256").write_text(digest+"\n","ascii")
    print(f"{len(index)} file archiviati.")
finally:
    tmp.unlink(missing_ok=True)
