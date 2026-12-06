"""Unit tests for bounded, headless InterpreterBridge task execution."""

import unittest
from unittest.mock import Mock

from workstation.interpreter_bridge import BridgeTask, InterpreterBridge
from workstation.runner import ProcessResult


class InterpreterBridgeTests(unittest.TestCase):
    def test_process_task_routes_to_runner(self) -> None:
        runner = Mock()
        runner.run_process.return_value = ProcessResult("ok", "", 0, 0.01)
        bridge = InterpreterBridge(runner=runner)

        result = bridge.execute(BridgeTask(kind="process", command=("tool", "arg")))

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["stdout"], "ok")
        runner.run_process.assert_called_once_with(("tool", "arg"), timeout=None, cwd=None)

    def test_powershell_failure_and_timeout_are_preserved(self) -> None:
        runner = Mock()
        runner.run_powershell.return_value = ProcessResult(
            "partial", "timed out", None, 1.0, timed_out=True, error="timeout"
        )
        bridge = InterpreterBridge(runner=runner)

        result = bridge.execute(BridgeTask(kind="powershell", prompt="Get-Process"))

        self.assertEqual(result["status"], "error")
        self.assertTrue(result["timed_out"])
        self.assertIsNone(result["returncode"])

    def test_prompt_routes_to_injected_runtime(self) -> None:
        runtime = Mock()
        runtime.run.return_value = {
            "status": "success",
            "model_used": "local-model",
            "result": "answer",
            "execution_time": 0.02,
        }
        bridge = InterpreterBridge(runtime=runtime)

        result = bridge.execute(
            BridgeTask(kind="prompt", prompt="hello", model="local-model")
        )

        self.assertEqual(result["result"], "answer")
        runtime.run.assert_called_once_with("hello", model="local-model")

    def test_prompt_without_runtime_returns_explicit_error(self) -> None:
        result = InterpreterBridge().execute(BridgeTask(kind="prompt", prompt="hello"))

        self.assertEqual(result["status"], "error")
        self.assertIn("No compatible AI runtime", result["result"])

    def test_session_runs_each_task_once_and_stops_after_failure(self) -> None:
        runner = Mock()
        runner.run_process.side_effect = [
            ProcessResult("ok", "", 0, 0.01),
            ProcessResult("", "failed", 2, 0.01),
        ]
        bridge = InterpreterBridge(runner=runner)
        tasks = [
            BridgeTask(kind="process", command=("first",)),
            BridgeTask(kind="process", command=("second",)),
            BridgeTask(kind="process", command=("must-not-run",)),
        ]

        result = bridge.run_session(tasks)

        self.assertEqual(result["status"], "error")
        self.assertEqual(len(result["results"]), 2)
        self.assertEqual(runner.run_process.call_count, 2)

    def test_session_caps_tasks_without_looping(self) -> None:
        runner = Mock()
        runner.run_process.return_value = ProcessResult("ok", "", 0, 0.01)
        bridge = InterpreterBridge(runner=runner, max_tasks=2)
        tasks = (BridgeTask(kind="process", command=(str(index),)) for index in range(10))

        result = bridge.run_session(tasks, stop_on_error=False)

        self.assertEqual(runner.run_process.call_count, 2)
        self.assertEqual(result["status"], "error")
        self.assertIn("limit reached", result["results"][-1]["error"])

    def test_invalid_task_and_session_limit_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            BridgeTask(kind="unsupported")
        with self.assertRaises(ValueError):
            InterpreterBridge(max_tasks=0)


if __name__ == "__main__":
    unittest.main()
