"""Unit tests for the dependency-free AI runtime."""

import sys
import unittest
from pathlib import Path
from urllib.error import URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.runtime import AIRuntime


class AIRuntimeTests(unittest.TestCase):
    def test_successful_mock_provider_execution(self) -> None:
        runtime = AIRuntime(default_model="mock-model")
        runtime.register_provider(
            "mock",
            lambda prompt, model, timeout: f"{model} answered: {prompt}",
        )
        runtime.register_model("mock-model", "mock")

        response = runtime.run("Ciao")

        self.assertEqual(response["status"], "success")
        self.assertEqual(response["model_used"], "mock-model")
        self.assertEqual(response["result"], "mock-model answered: Ciao")
        self.assertIsInstance(response["execution_time"], float)
        self.assertGreaterEqual(response["execution_time"], 0.0)

    def test_offline_provider_returns_structured_error(self) -> None:
        runtime = AIRuntime()

        def offline_provider(prompt: str, model: str, timeout: float | None) -> str:
            raise URLError("connection refused")

        runtime.register_provider("offline", offline_provider)
        runtime.register_model("offline-model", "offline")
        response = runtime.run("Prova", model="offline-model")

        self.assertEqual(response["status"], "error")
        self.assertEqual(response["model_used"], "offline-model")
        self.assertIn("connection refused", response["result"])
        self.assertIsInstance(response["execution_time"], float)

    def test_provider_timeout_returns_structured_error(self) -> None:
        runtime = AIRuntime()

        def slow_provider(prompt: str, model: str, timeout: float | None) -> str:
            raise TimeoutError("request expired")

        runtime.register_provider("slow", slow_provider)
        runtime.register_model("slow-model", "slow")
        response = runtime.run("Prova", model="slow-model")

        self.assertEqual(response["status"], "error")
        self.assertIn("TimeoutError", response["result"])
        self.assertIn("request expired", response["result"])

    def test_unknown_model_returns_structured_error(self) -> None:
        runtime = AIRuntime()
        response = runtime.run("Prova", model="missing-model")

        self.assertEqual(response["status"], "error")
        self.assertEqual(response["model_used"], "missing-model")
        self.assertIn("model is not registered", response["result"])


if __name__ == "__main__":
    unittest.main()
