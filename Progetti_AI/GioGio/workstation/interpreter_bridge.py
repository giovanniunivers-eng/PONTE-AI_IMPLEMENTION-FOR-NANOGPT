from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union

VALID_KINDS = {"process", "powershell", "prompt"}

@dataclass
class BridgeTask:
    kind: str
    command: Optional[Union[Tuple[str, ...], List[str], str]] = None
    prompt: Optional[str] = None
    model: Optional[str] = None
    timeout: Optional[float] = None
    cwd: Optional[str] = None

    def __post_init__(self) -> None:
        if self.kind not in VALID_KINDS:
            raise ValueError(f"Unsupported task kind: {self.kind}")

class InterpreterBridge:
    def __init__(self, runner: Optional[Any] = None, runtime: Optional[Any] = None, max_tasks: int = 50) -> None:
        if max_tasks <= 0:
            raise ValueError("max_tasks must be greater than 0")
        self.runner = runner
        self.runtime = runtime
        self.max_tasks = max_tasks

    def _fmt(self, res: Any) -> Dict[str, Any]:
        if isinstance(res, dict):
            return res
        rc = getattr(res, "returncode", None)
        to = bool(getattr(res, "timed_out", False))
        err = getattr(res, "error", None)
        ok = (rc == 0) and (not to) and (not err)
        return {"status": "success" if ok else "error", "stdout": getattr(res, "stdout", ""), "stderr": getattr(res, "stderr", ""), "returncode": rc, "elapsed": getattr(res, "elapsed", 0.0), "timed_out": to, "error": err}

    def execute(self, task: BridgeTask) -> Dict[str, Any]:
        if task.kind == "process":
            if self.runner is None:
                return {"status": "error", "error": "No runner configured"}
            return self._fmt(self.runner.run_process(task.command, timeout=task.timeout, cwd=task.cwd))
        if task.kind == "powershell":
            if self.runner is None:
                return {"status": "error", "error": "No runner configured"}
            cmd = task.prompt if task.prompt is not None else task.command
            return self._fmt(self.runner.run_powershell(cmd, timeout=task.timeout, cwd=task.cwd))
        if task.kind == "prompt":
            if self.runtime is None:
                msg = "No compatible AI runtime configured"
                return {"status": "error", "result": msg, "error": msg}
            out = self.runtime.run(task.prompt, model=task.model) if task.model is not None else self.runtime.run(task.prompt)
            return out if isinstance(out, dict) else {"status": "success", "result": out}
        return {"status": "error", "error": f"Unsupported kind: {task.kind}"}

    def run_session(self, tasks: Iterable[BridgeTask], stop_on_error: bool = True) -> Dict[str, Any]:
        results: List[Dict[str, Any]] = []
        executed = 0
        for task in tasks:
            if executed >= self.max_tasks:
                results.append({"status": "error", "error": "Session task limit reached"})
                break
            res = self.execute(task)
            results.append(res)
            executed += 1
            if stop_on_error and res.get("status") == "error":
                break
        overall = "error" if any(r.get("status") == "error" for r in results) else "success"
        return {"status": overall, "results": results}
