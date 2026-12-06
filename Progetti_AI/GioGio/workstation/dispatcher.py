import json
import subprocess
import time
from pathlib import Path

PROJECT_ROOT = Path(r"D:\Progetti_AI\GioGio")
VENV_PYTHON = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
PAIW_PYTHON = Path(r"C:\Users\Manuel\.openinterpreter\plugins\cache\paiw-local\personal-ai-workstation\0.1.0\.venv\Scripts\python.exe")

class CommandDispatcher:
    def execute(self, task: dict) -> dict:
        t0 = time.time()
        task_id = task.get("task_id", "unknown")
        target = str(task.get("target", "powershell")).lower()
        cmd = task.get("command") or task.get("cmd") or ""
        timeout = int(task.get("timeout", 600))

        try:
            if target == "interpreter":
                py_bin = str(PAIW_PYTHON if PAIW_PYTHON.exists() else VENV_PYTHON)
                code = (
                    "from interpreter import interpreter; "
                    "interpreter.auto_run = True; "
                    f"out = interpreter.chat({json.dumps(cmd)}); "
                    "print(out)"
                )
                proc = subprocess.run(
                    [py_bin, "-c", code],
                    cwd=str(PROJECT_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=timeout
                )
            elif target == "python":
                proc = subprocess.run(
                    [str(VENV_PYTHON), "-c", cmd],
                    cwd=str(PROJECT_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=timeout
                )
            else:
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                    cwd=str(PROJECT_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=timeout
                )

            elapsed = int((time.time() - t0) * 1000)
            return {
                "task_id": task_id,
                "status": "ok" if proc.returncode == 0 else "error",
                "returncode": proc.returncode,
                "execution_time_ms": elapsed,
                "stdout": (proc.stdout or "")[-4000:],
                "stderr": (proc.stderr or "")[-2000:],
            }
        except Exception as e:
            elapsed = int((time.time() - t0) * 1000)
            return {
                "task_id": task_id,
                "status": "exception",
                "execution_time_ms": elapsed,
                "error": str(e),
            }
