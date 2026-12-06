"""One background PowerShell session per Workflow; no action or duration quota."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import uuid


def _write_json(path, value):
    temporary = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class PersistentPowerShell:
    def __init__(self, workspace, control, job_id=None, error_type=RuntimeError):
        self.workspace = Path(workspace).resolve(strict=True)
        self.control, self.error_type = control, error_type
        label = re.sub(
            r"[^A-Za-z0-9_.-]", "_", str(job_id or "job")
        )[:80]
        self.directory = (
            self.workspace / ".ponte-runs" / (label + "_" + uuid.uuid4().hex)
        )
        self.process = self.console = None
        self.closed = False

    def _start(self):
        if self.closed:
            raise self.error_type(
                "Sessione PowerShell chiusa; nessuna azione e' stata ripetuta."
            )
        if self.process is not None:
            if self.process.poll() is not None:
                raise self.error_type(
                    "Il worker PowerShell e' terminato; "
                    "verificare gli effetti prima di ripartire."
                )
            return
        if os.name != "nt":
            raise self.error_type("Il worker PowerShell richiede Windows.")
        shell = shutil.which("pwsh.exe") or shutil.which("powershell.exe")
        if not shell:
            raise self.error_type("PowerShell non disponibile nel PATH.")

        self.directory.mkdir(parents=True, exist_ok=False)
        self.console = (self.directory / "console.log").open("ab", buffering=0)
        try:
            # Bypass riguarda soltanto questo figlio, come nel runner originale.
            # Nessuna elevazione e nessuna modifica delle policy globali.
            self.process = subprocess.Popen(
                [
                    shell, "-NoProfile", "-NonInteractive",
                    "-ExecutionPolicy", "Bypass", "-File",
                    str(Path(__file__).with_name("ponte_worker.ps1")),
                    "-Mailbox", str(self.directory),
                    "-Workspace", str(self.workspace)
                ],
                cwd=str(self.workspace),
                stdin=subprocess.DEVNULL,
                stdout=self.console,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except BaseException:
            self.console.close()
            self.console = None
            raise

    def execute(self, script, description, action_number):
        if not isinstance(script, str) or not script.strip():
            raise self.error_type("L'azione PowerShell e' vuota.")
        self.control.before_send()
        self._start()

        action_id = f"{action_number:06d}_{uuid.uuid4().hex}"
        folder = self.directory / action_id
        folder.mkdir()
        script_path = folder / "azione.ps1"
        state_path = folder / "stato.json"
        result_path = folder / "esito.json"
        output_path = folder / "output.log"

        script_path.write_text(
            script, encoding="utf-8-sig", newline="\n"
        )
        request = dict(
            id=action_id,
            script_path=str(script_path),
            result_path=str(result_path),
            output_path=str(output_path),
            description=str(description or "")
        )
        _write_json(state_path, dict(state="dispatching", **request))
        request_directory = self.directory / "requests"
        request_directory.mkdir(exist_ok=True)
        request_path = request_directory / f"{action_id}.json"
        self.control.report(
            f"PowerShell in background: azione {action_number}. "
            f"Log: {output_path}"
        )

        try:
            self.control.check()
            _write_json(request_path, request)

            # Nessun timeout dell'azione.
            while not result_path.exists():
                self.control.check()
                if self.process.poll() is not None:
                    raise self.error_type(
                        "PowerShell terminato senza esito: "
                        f"azione incerta, non reinviata. Registro: {state_path}"
                    )
                time.sleep(0.15)

            result = json.loads(
                result_path.read_text(encoding="utf-8-sig")
            )
            if (
                not isinstance(result, dict)
                or result.get("id") != action_id
                or type(result.get("exit_code")) is not int
            ):
                raise self.error_type(
                    f"Esito PowerShell non valido: {result_path}"
                )
            _write_json(
                state_path,
                dict(state="finished", **request, exit_code=result["exit_code"])
            )
        except BaseException as exc:
            try:
                _write_json(
                    state_path,
                    dict(state="uncertain", **request, reason=str(exc))
                )
            finally:
                self._kill_tree()
            raise

        # Solo l'estratto per il modello viene abbreviato.
        # output.log conserva il flusso completo.
        with output_path.open("rb") as stream:
            first = stream.read(18001)
            if len(first) <= 18000:
                output = first.decode("utf-8", errors="replace")
            else:
                stream.seek(max(0, output_path.stat().st_size - 12000))
                output = (
                    first[:5000].decode("utf-8", errors="replace")
                    + "\n[estratto; output completo nel log]\n"
                    + stream.read().decode("utf-8", errors="replace")
                )

        result.update(
            output=output,
            script_path=str(script_path),
            result_path=str(result_path),
            log_path=str(output_path),
            console_log_path=str(self.directory / "console.log")
        )
        self.control.report(
            f"PowerShell: azione {action_number} terminata, "
            f"codice {result['exit_code']}."
        )
        return result

    def _kill_tree(self):
        if self.process is not None and self.process.poll() is None:
            try:
                subprocess.run(
                    ["taskkill.exe", "/PID", str(self.process.pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    check=False,
                    timeout=5
                )
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait()
        self.closed = True

    def close(self):
        if (
            not self.closed
            and self.process is not None
            and self.process.poll() is None
        ):
            (self.directory / "stop").touch()
            try:
                # Attesa di chiusura, non scadenza di un'azione.
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._kill_tree()
        self.closed = True
        if self.console is not None:
            self.console.close()
            self.console = None
