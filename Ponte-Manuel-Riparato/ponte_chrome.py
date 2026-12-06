"""Adotta il Chrome gia' aperto; conserva il profilo in situ, senza copiarlo."""
import base64
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import uuid
from urllib.parse import urlsplit


def load_object(path):
    if not path.exists():
        return {}
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Configurazione non valida: {path}")
    return value


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with tmp.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def windows_argv(command):
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    shell.CommandLineToArgvW.argtypes = [
        ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)
    ]
    shell.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    count = ctypes.c_int()
    args = shell.CommandLineToArgvW(command, ctypes.byref(count))
    if not args:
        raise OSError(ctypes.get_last_error(), "CommandLineToArgvW")
    try:
        return [args[i] for i in range(count.value)]
    finally:
        kernel.LocalFree(ctypes.cast(args, ctypes.c_void_p))


def option(args, name):
    values = []
    for i, arg in enumerate(args):
        if arg.startswith(name + "="):
            values.append(arg.split("=", 1)[1])
        elif arg == name:
            values.append(args[i + 1] if i + 1 < len(args) else "")
    if len(set(values)) > 1:
        raise ValueError(f"Parametro Chrome ambiguo: {name}")
    return values[-1] if values else None


def canonical(path):
    return os.path.normcase(os.path.realpath(path))


class ChromeSession:
    def __init__(self, tools, cdp, error=RuntimeError, state_path=None):
        self.tools, self.cdp, self.error = Path(tools), cdp, error
        local = Path(os.environ.get(
            "LOCALAPPDATA", str(Path.home() / "AppData/Local")
        ))
        self.state_path = (
            Path(state_path) if state_path else
            local / "PonteManuelRiparato/chrome-session.json"
        )

    def snapshot(self):
        if os.name != "nt":
            raise self.error(
                "L'adozione del Chrome aperto va eseguita sul PC Windows."
            )
        shell = shutil.which("powershell.exe") or shutil.which("pwsh.exe")
        if not shell:
            raise self.error(
                "PowerShell non disponibile per identificare Chrome."
            )
        script = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$listeners = @(Get-NetTCPConnection -State Listen | Where-Object {
    $_.LocalPort -in @(9222,9223) -and
    $_.LocalAddress -in @('127.0.0.1','::1','0.0.0.0','::')
})
$rows = @(foreach ($listener in $listeners) {
    $browserProcessId = [int]$listener.OwningProcess
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$browserProcessId"
    [pscustomobject]@{
        port=[int]$listener.LocalPort
        pid=$browserProcessId
        executable=$proc.ExecutablePath
        command=$proc.CommandLine
        created=[string]$proc.CreationDate
    }
})
$rows += @(Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" |
    ForEach-Object {
        [pscustomobject]@{
            port=$null
            pid=[int]$_.ProcessId
            executable=$_.ExecutablePath
            command=$_.CommandLine
            created=[string]$_.CreationDate
        }
    })
ConvertTo-Json -InputObject $rows -Depth 4 -Compress
"""
        encoded = base64.b64encode(
            script.encode("utf-16-le")
        ).decode("ascii")
        proc = subprocess.run(
            [shell, "-NoProfile", "-NonInteractive",
             "-EncodedCommand", encoded],
            capture_output=True, encoding="utf-8-sig", errors="strict",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        if proc.returncode:
            raise self.error(
                "Impossibile identificare il processo Chrome; "
                "nessuna sessione modificata. " + proc.stderr.strip()
            )
        rows = json.loads(proc.stdout)
        return rows if isinstance(rows, list) else [rows]

    def candidates(self, rows):
        found = []
        for port in (9222, 9223):
            owners = {
                r["pid"]: r for r in rows if r.get("port") == port
            }
            if len(owners) != 1:
                continue
            row = next(iter(owners.values()))
            exe, command = row.get("executable"), row.get("command")
            if not exe or Path(exe).name.casefold() != "chrome.exe" or not command:
                continue
            args = windows_argv(command)
            if any(a in args for a in ("--incognito", "--guest")):
                continue
            raw = option(args, "--user-data-dir")
            if not raw or option(args, "--remote-debugging-port") not in (
                str(port), "0"
            ):
                continue
            directory = Path(raw)
            if not directory.is_absolute() or not directory.is_dir():
                continue
            directory = directory.resolve(strict=True)
            profile = option(args, "--profile-directory")
            if profile and (
                Path(profile).name != profile or profile in (".", "..")
                or not (directory / profile).is_dir()
            ):
                continue
            try:
                version = self.cdp(port, "/json/version")
                tabs = self.cdp(port, "/json/list")
            except (OSError, ValueError):
                continue
            if not isinstance(version, dict) or not str(
                version.get("Browser", "")
            ).startswith("Chrome/"):
                continue
            socket_url = version.get("webSocketDebuggerUrl")
            parsed = urlsplit(socket_url or "")
            if (
                parsed.scheme != "ws"
                or parsed.hostname not in ("127.0.0.1", "localhost", "::1")
                or parsed.port != port
                or not parsed.path.startswith("/devtools/browser/")
            ):
                continue
            # Senza flag esplicito non inventare "Default".
            found.append({
                "chrome": str(Path(exe).resolve()),
                "user_data_dir": str(directory),
                "profile": profile,
                "port": port,
                "pid": row["pid"],
                "created": row.get("created"),
                "browser_id": socket_url,
                "tabs": [t for t in tabs if isinstance(t, dict)]
                        if isinstance(tabs, list) else []
            })
        return found

    def select(self, items, saved, config):
        if saved:
            matches = [
                x for x in items
                if canonical(x["user_data_dir"]) ==
                   canonical(saved["user_data_dir"])
                and (
                    not saved.get("profile") or not x.get("profile")
                    or x["profile"] == saved["profile"]
                )
            ]
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                raise self.error(
                    "Piu' istanze corrispondono al profilo salvato; "
                    "nessuna viene chiusa o sostituita."
                )
            return None

        bound = load_object(
            self.tools / "PontePersonale/stato-locale/scheda-gemini.json"
        )
        legacy = load_object(self.tools / "ponte-locale.json")
        urls = config.get("urls", {})
        wanted = urls.get("gemini", "") if isinstance(urls, dict) else ""
        wanted = wanted if isinstance(wanted, str) else ""
        specific = urlsplit(wanted).path.rstrip("/").split("/")[-1] not in (
            "", "app"
        )
        hints = [
            lambda x: bool(bound.get("abilitato")) and any(
                t.get("id") == bound.get("scheda")
                and t.get("url") == bound.get("url")
                for t in x["tabs"]
            ),
            lambda x: bool(specific) and any(
                t.get("url", "").rstrip("/") == wanted.rstrip("/")
                for t in x["tabs"]
            ),
            lambda x: bool(legacy.get("user_data_dir"))
                and canonical(x["user_data_dir"]) ==
                    canonical(legacy["user_data_dir"]),
            lambda x: any(
                urlsplit(t.get("url", "")).hostname == "gemini.google.com"
                for t in x["tabs"]
            )
        ]
        for hint in hints:
            matches = [x for x in items if hint(x)]
            if len(matches) == 1:
                return matches[0]
        if len(items) == 1:
            return items[0]
        if len(items) > 1:
            raise self.error(
                "Due Chrome del ponte risultano aperti: identificare quello "
                "della scheda Gemini collegata, senza sostituire profili."
            )
        return None

    def save(self, identity):
        kept = {
            key: value for key, value in identity.items() if key != "tabs"
        }
        temp = os.environ.get("TEMP")
        kept["temporary_location"] = bool(
            temp and Path(canonical(identity["user_data_dir"])).is_relative_to(
                Path(canonical(temp))
            )
        )
        atomic_json(self.state_path, kept)

    def ensure(self, config, launch=False):
        saved = load_object(self.state_path)
        if saved and (
            not isinstance(saved.get("user_data_dir"), str)
            or not saved["user_data_dir"]
            or not isinstance(saved.get("chrome"), str)
            or not saved["chrome"]
            or type(saved.get("port")) is not int
            or saved["port"] not in (9222, 9223)
            or (
                saved.get("profile") is not None
                and not isinstance(saved["profile"], str)
            )
        ):
            raise self.error(
                f"Configurazione Chrome incompleta: {self.state_path}"
            )

        rows = self.snapshot()
        identity = self.select(self.candidates(rows), saved, config)
        if identity:
            self.save(identity)
            return identity

        if not saved:
            raise self.error(
                "Non ho identificato il Chrome gia' autenticato. "
                "Conservare la finestra aperta e risolvere l'identificazione; "
                "non creare un profilo nuovo."
            )
        if not launch:
            raise self.error(
                "Il profilo Chrome salvato non e' aperto: usare Apri Chrome "
                "del ponte per riaprire quello stesso profilo."
            )

        directory = Path(saved["user_data_dir"])
        executable = Path(saved["chrome"])
        if (
            not directory.is_absolute() or not directory.is_dir()
            or not executable.is_file()
            or executable.name.casefold() != "chrome.exe"
        ):
            raise self.error(
                "Il percorso salvato non esiste piu': "
                "nessuna cartella sostitutiva e' stata creata."
            )

        profile = saved.get("profile")
        if profile and (
            Path(profile).name != profile or profile in (".", "..")
            or not (directory / profile).is_dir()
        ):
            raise self.error(
                "Il sottoprofilo salvato manca o non e' valido; "
                "non ne creo uno vuoto."
            )
        if any(row.get("port") == saved["port"] for row in rows):
            raise self.error(
                "La porta salvata e' occupata da un altro processo; "
                "non termino processi e non cambio profilo."
            )

        for row in rows:
            if (
                row.get("command") and row.get("executable")
                and Path(row["executable"]).name.casefold() == "chrome.exe"
            ):
                args = windows_argv(row["command"])
                raw = option(args, "--user-data-dir")
                if (
                    raw and canonical(raw) == canonical(directory)
                    and option(args, "--type") is None
                ):
                    raise self.error(
                        "Questo profilo e' gia' aperto senza il CDP atteso: "
                        "conservo il processo e segnalo il collegamento "
                        "da ripristinare."
                    )

        args = [
            str(executable),
            f"--remote-debugging-port={saved['port']}",
            "--remote-debugging-address=127.0.0.1",
            f"--user-data-dir={directory}",
            "--no-first-run",
            "--no-default-browser-check"
        ]
        if saved.get("profile"):
            args.append(f"--profile-directory={saved['profile']}")
        subprocess.Popen(
            args, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

        # Verifica di avvio: non arresta Chrome alla scadenza.
        until = time.monotonic() + 20
        while time.monotonic() < until:
            time.sleep(0.5)
            try:
                self.cdp(saved["port"], "/json/version")
            except (OSError, ValueError):
                continue
            identity = self.select(
                self.candidates(self.snapshot()), saved, config
            )
            if identity:
                self.save(identity)
                return identity
        raise self.error(
            "Avvio richiesto con il profilo salvato; Chrome non ancora pronto. "
            "Nessun secondo avvio e nessuna chiusura."
        )


