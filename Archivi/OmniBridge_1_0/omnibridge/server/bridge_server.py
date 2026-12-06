"""Run with ``python -m server.bridge_server --help``.

This program deliberately executes code with the current account's privileges.
The working directory, Python's -I flag and process groups are NOT a sandbox.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import hmac
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.responses import JSONResponse

MAX_BODY_BYTES = 128 * 1024
MAX_CODE_CHARS = 65_536
MAX_OUTPUT_BYTES = 65_536
MAX_JOBS = 256
PORT = 8000
TERMINAL = {"completed", "cancelled", "failed"}


class CodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: uuid.UUID
    language: Literal["python", "powershell", "bash"] = "python"
    code: str = Field(min_length=1, max_length=MAX_CODE_CHARS)
    timeout_seconds: int = Field(default=30, ge=1, le=120, strict=True)

    @field_validator("code")
    @classmethod
    def nonempty_code(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("Il codice deve contenere testo e non byte NUL.")
        return value


@dataclass(frozen=True)
class Settings:
    extension_id: str
    workspace: Path
    token: str = field(repr=False)
    enable_shell: bool = False

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-p]{32}", self.extension_id):
            raise ValueError("ID estensione non valido: servono 32 caratteri a-p.")
        if not self.workspace.is_dir():
            raise ValueError("La directory di lavoro deve esistere.")
        if len(self.token) < 32 or not self.token.isascii():
            raise ValueError("Il token deve essere ASCII e lungo almeno 32 caratteri.")

    @property
    def origin(self) -> str:
        return f"chrome-extension://{self.extension_id}"


class RequestGuard:
    """Validate before parsing JSON; CORS is additional browser policy, not auth."""

    def __init__(self, app, settings: Settings):
        self.app, self.settings = app, settings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        pairs = scope.get("headers", [])
        headers = dict(pairs)
        origin = headers.get(b"origin", b"").decode("latin-1")

        async def reject(status: int, detail: str):
            extra = {"Cache-Control": "no-store"}
            if origin == self.settings.origin:
                extra.update({"Access-Control-Allow-Origin": origin, "Vary": "Origin"})
            await JSONResponse({"detail": detail}, status_code=status, headers=extra)(scope, receive, send)

        for name in (b"host", b"authorization", b"origin", b"content-length", b"content-type"):
            if sum(key == name for key, _ in pairs) > 1:
                return await reject(400, "Header duplicato.")
        if headers.get(b"host") not in (b"127.0.0.1", b"127.0.0.1:8000"):
            return await reject(400, "Host non consentito; usare 127.0.0.1:8000.")
        if b"origin" in headers and origin != self.settings.origin:
            return await reject(403, "Origin non consentita.")
        # Browser preflights never carry the Bearer token. CORSMiddleware checks
        # requested methods/headers; no application action is reachable by OPTIONS.
        if scope["method"] == "OPTIONS":
            return await self.app(scope, receive, send)
        expected = f"Bearer {self.settings.token}".encode("ascii")
        authorization = headers.get(b"authorization", b"")
        if len(authorization) > 256 or not hmac.compare_digest(authorization, expected):
            return await reject(401, "Token assente o non valido.")

        body = b""
        if scope["method"] in {"POST", "PUT", "PATCH"}:
            media = headers.get(b"content-type", b"").split(b";", 1)[0].strip().lower()
            if media != b"application/json":
                return await reject(415, "Content-Type application/json richiesto.")
            try:
                declared = int(headers.get(b"content-length", b"0"))
                if declared < 0:
                    raise ValueError
            except ValueError:
                return await reject(400, "Content-Length non valido.")
            if declared > MAX_BODY_BYTES:
                return await reject(413, "Richiesta troppo grande.")
            parts, size = [], 0
            try:
                async with asyncio.timeout(5):
                    while True:
                        event = await receive()
                        if event["type"] == "http.disconnect":
                            return
                        chunk = event.get("body", b"")
                        size += len(chunk)
                        if size > MAX_BODY_BYTES:
                            return await reject(413, "Richiesta troppo grande.")
                        if chunk:
                            parts.append(chunk)
                        if not event.get("more_body", False):
                            break
                body = b"".join(parts)
            except TimeoutError:
                return await reject(408, "Timeout durante la lettura della richiesta.")

        delivered = False

        async def replay():
            nonlocal delivered
            if not delivered and scope["method"] in {"POST", "PUT", "PATCH"}:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        async def no_cache(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + [(b"cache-control", b"no-store")]
            await send(message)

        await self.app(scope, replay, no_cache)


def child_environment() -> dict[str, str]:
    """Reduce accidental secret inheritance; this does NOT restrict file access."""
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "LC_CTYPE"}
    return {key: value for key, value in os.environ.items() if key.upper() in allowed}


def stop_process_tree(process: subprocess.Popen) -> None:
    """Best effort only: a hostile child can detach/escape this process tree."""
    if os.name == "nt":
        executable = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe")
        try:
            subprocess.run([executable, "/PID", str(process.pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False,
                           env=child_environment())
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if process.poll() is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass


class BoundedOutput:
    def __init__(self):
        self.buffers = {"stdout": bytearray(), "stderr": bytearray()}
        self.size, self.truncated = 0, False
        self.lock = threading.Lock()

    def drain(self, stream, name: str) -> None:
        try:
            while data := stream.read(8192):
                with self.lock:
                    space = max(0, MAX_OUTPUT_BYTES - self.size)
                    self.buffers[name].extend(data[:space])
                    self.size += min(space, len(data))
                    self.truncated |= len(data) > space
        except (OSError, ValueError):
            pass
        finally:
            stream.close()

    def snapshot(self) -> tuple[str, str, bool]:
        with self.lock:
            return (self.buffers["stdout"].decode("utf-8", errors="replace"),
                    self.buffers["stderr"].decode("utf-8", errors="replace"), self.truncated)


@dataclass
class Job:
    request: CodeRequest
    fingerprint: str
    status: str = "queued"
    result: dict | None = None
    cancel: threading.Event = field(default_factory=threading.Event)

    def snapshot(self) -> dict:
        identifier = str(self.request.request_id)
        return {"job_id": identifier, "request_id": identifier, "status": self.status, "result": self.result}


class JobManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.lock = threading.RLock()
        self.jobs: dict[str, Job] = {}
        self.active: str | None = None
        self.closed, self.cleanup_failed = False, False
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="omnibridge")
        self.shells: dict[str, str] = {}
        if settings.enable_shell:
            for language, candidates in {"powershell": ["pwsh", "powershell"], "bash": ["bash"]}.items():
                for candidate in candidates:
                    if executable := shutil.which(candidate):
                        self.shells[language] = executable
                        break

    @property
    def languages(self) -> list[str]:
        return ["python", *self.shells]

    def submit(self, request: CodeRequest) -> dict:
        identifier = str(request.request_id)
        fingerprint = hashlib.sha256(request.model_dump_json().encode("utf-8")).hexdigest()
        with self.lock:
            if existing := self.jobs.get(identifier):
                if existing.fingerprint != fingerprint:
                    raise HTTPException(409, "request_id già usato con un contenuto diverso.")
                return existing.snapshot()
            if self.closed or self.cleanup_failed:
                raise HTTPException(503, "Executor fermato: riavviare il server dopo aver controllato i processi.")
            if request.language not in self.languages:
                raise HTTPException(422, "Linguaggio disabilitato o interprete non disponibile.")
            if self.active is not None:
                raise HTTPException(429, "Un altro job è in esecuzione.")
            if len(self.jobs) >= MAX_JOBS:
                raise HTTPException(503, "Registro di 256 job pieno: riavviare il server e avviare una nuova sessione.")
            job = Job(request, fingerprint)
            self.jobs[identifier], self.active = job, identifier
            self.executor.submit(self._run, identifier)
            return job.snapshot()

    def get(self, identifier: str, cancel: bool = False) -> dict:
        with self.lock:
            if identifier not in self.jobs:
                raise HTTPException(404, "Job non trovato.")
            job = self.jobs[identifier]
            if cancel and job.status not in TERMINAL:
                job.cancel.set()
            return job.snapshot()

    def close(self) -> None:
        with self.lock:
            self.closed = True
            for job in self.jobs.values():
                if job.status not in TERMINAL:
                    job.cancel.set()
        self.executor.shutdown(wait=True, cancel_futures=False)

    def _command(self, request: CodeRequest, directory: str) -> list[str]:
        suffix = {"python": ".py", "powershell": ".ps1", "bash": ".sh"}[request.language]
        path = Path(directory) / f"job{suffix}"
        code = request.code
        if request.language == "powershell":
            code = "$ErrorActionPreference = 'Stop'\n[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)\n$OutputEncoding = [Console]::OutputEncoding\n" + code
        path.write_text(code, encoding="utf-8-sig" if request.language == "powershell" else "utf-8")
        if request.language == "python":
            return [sys.executable, "-I", "-u", "-X", "utf8", str(path)]
        if request.language == "powershell":
            return [self.shells["powershell"], "-NoProfile", "-NonInteractive", "-File", str(path)]
        return [self.shells["bash"], "--noprofile", "--norc", str(path)]

    def _run(self, identifier: str) -> None:
        start = time.monotonic()
        with self.lock:
            job = self.jobs[identifier]
            job.status = "running"
        output = BoundedOutput()
        process = None
        windows_job = None
        readers = []
        timed_out = cancelled = cleanup_incomplete = False
        returncode, error = None, None

        def terminate():
            nonlocal cleanup_incomplete
            try:
                if windows_job is not None:
                    windows_job.close()
                elif process is not None:
                    stop_process_tree(process)
            except Exception:
                # Always finish bookkeeping, even when group termination fails.
                cleanup_incomplete = True
                if process is not None and process.poll() is None:
                    try:
                        process.kill()
                    except OSError:
                        pass

        try:
            if job.cancel.is_set():
                cancelled = True
            else:
                with tempfile.TemporaryDirectory(prefix="omnibridge-") as directory:
                    command = self._command(job.request, directory)
                    if os.name == "nt":
                        from .windows_job import launch_in_job
                        process, windows_job = launch_in_job(command, cwd=self.settings.workspace, env=child_environment())
                    else:
                        process = subprocess.Popen(command, cwd=self.settings.workspace, env=child_environment(),
                                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                                   close_fds=True, start_new_session=True)
                    for name in ("stdout", "stderr"):
                        reader = threading.Thread(target=output.drain, args=(getattr(process, name), name), daemon=True)
                        reader.start()
                        readers.append(reader)
                    deadline = start + job.request.timeout_seconds
                    while process.poll() is None:
                        cancelled = job.cancel.is_set()
                        timed_out = time.monotonic() >= deadline
                        if cancelled or timed_out:
                            terminate()
                            break
                        job.cancel.wait(0.025)
                    # Clean up conventional descendants even if their parent exits.
                    terminate()
                    try:
                        returncode = process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        cleanup_incomplete = True
                    for reader in readers:
                        reader.join(timeout=1)
                    cleanup_incomplete |= any(reader.is_alive() for reader in readers)
        except Exception as exc:
            # No token or request code is interpolated into error messages.
            error = f"{type(exc).__name__}: {exc}"
        finally:
            # Closing the Windows job also terminates descendants whose parent
            # already exited, including those with redirected stdout/stderr.
            if windows_job is not None:
                terminate()
            if process is not None and process.poll() is None:
                terminate()
                try:
                    process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    cleanup_incomplete = True
            stdout, stderr, truncated = output.snapshot()
            if cleanup_incomplete:
                error = "Pulizia dei processi incompleta: controllare i processi locali prima di riavviare il server."
            elif timed_out:
                error = "Tempo massimo di esecuzione superato."
            elif cancelled:
                error = "Job annullato."
            result = {"success": returncode == 0 and not (error or timed_out or cancelled),
                      "stdout": stdout, "stderr": stderr, "returncode": returncode, "error": error,
                      "timed_out": timed_out, "cancelled": cancelled, "output_truncated": truncated,
                      "duration_ms": round((time.monotonic() - start) * 1000, 1)}
            with self.lock:
                self.cleanup_failed |= cleanup_incomplete
                job.result = result
                job.status = "failed" if cleanup_incomplete else "cancelled" if cancelled else "failed" if error and not timed_out else "completed"
                self.active = None


def create_app(settings: Settings) -> FastAPI:
    manager = JobManager(settings)
    server_id = str(uuid.uuid4())

    @asynccontextmanager
    async def lifespan(_app):
        yield
        await asyncio.to_thread(manager.close)

    app = FastAPI(title="OmniBridge local relay", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.manager = manager

    @app.get("/health")
    def health():
        return {"status": "active", "server_id": server_id, "workspace": str(settings.workspace),
                "languages": manager.languages, "limits": {"max_code_chars": MAX_CODE_CHARS,
                "max_timeout_seconds": 120, "max_output_bytes": MAX_OUTPUT_BYTES}}

    @app.post("/jobs", status_code=202)
    def submit(request: CodeRequest):
        return manager.submit(request)

    @app.get("/jobs/{identifier}")
    def get_job(identifier: uuid.UUID):
        return manager.get(str(identifier))

    @app.post("/jobs/{identifier}/cancel")
    def cancel_job(identifier: uuid.UUID):
        return manager.get(str(identifier), cancel=True)

    app.add_middleware(CORSMiddleware, allow_origins=[settings.origin], allow_credentials=False,
                       allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"], max_age=600)
    app.add_middleware(RequestGuard, settings=settings)
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="OmniBridge: esecuzione locale autenticata, senza sandbox.")
    parser.add_argument("--extension-id", required=True, help="ID della propria estensione Chrome (32 caratteri a-p).")
    parser.add_argument("--workspace", type=Path, required=True, help="Directory di lavoro esistente; non è un confine di sicurezza.")
    parser.add_argument("--allow-host-execution", action="store_true", help="Accetta l'esecuzione con i privilegi di questo account.")
    parser.add_argument("--enable-shell", action="store_true", help="Abilita PowerShell/bash se presenti, oltre a Python.")
    args = parser.parse_args()
    if not args.allow_host_execution:
        parser.error("Per eseguire codice sul computer aggiungere esplicitamente --allow-host-execution.")
    token = secrets.token_urlsafe(32)
    try:
        settings = Settings(args.extension_id, args.workspace.expanduser().resolve(strict=True), token, args.enable_shell)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    app = create_app(settings)
    print("\nOmniBridge — esecuzione HOST (non sandbox).", flush=True)
    print(f"Directory iniziale: {settings.workspace}\nOrigine autorizzata: {settings.origin}", flush=True)
    print("Token per il popup dell'estensione (non incollarlo nella chat):", flush=True)
    print(token, flush=True)
    print("Il token e il registro job cambiano a ogni riavvio. Ctrl+C arresta il server.\n", flush=True)
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=PORT, workers=1, access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
