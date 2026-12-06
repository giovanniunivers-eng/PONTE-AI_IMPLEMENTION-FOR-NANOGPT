import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch


QWEN = "qwen3-embedding-0-6b-gguf-yll"
GEMMA = "oi-embeddinggemma-2"
LEGACY = ("qwen3-embedding-0-6b-gguf-pzx", "oi-gte-qwen2-embeddings", "oi-jina-reranker")
CANONICAL = Path.home() / "Documents" / "Interpreter-Tools" / "hf_endpoint_switch.py"


@unittest.skipUnless(sys.platform == "win32", "Il wrapper canonico usa il lock di Windows.")
class AlternanzaHuggingFaceTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("urllib.request.urlopen", side_effect=AssertionError("Rete vietata nella prova locale.")))
        client = types.ModuleType("hf_endpoints")
        client.CONFIG = self.directory / "configurazione-fixture.json"
        client.token = lambda name: self.fail("Il collaudo non deve leggere token reali.")
        spec = importlib.util.spec_from_file_location("hf_switch_fixture", CANONICAL)
        self.switch = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"hf_endpoints": client}), patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(self.switch)
        self.switch.LOCK = self.directory / "hf-endpoint-exclusive.lock"
        self.audit_path = self.directory / "hf-endpoint-last-switch.json"

        self.states = dict.fromkeys((QWEN, GEMMA, *LEGACY), "paused")
        self.mutations = []
        self.refuse_pause = set()
        self.config = {
            "namespace": "fixture",
            "exclusive_switching": {
                "enabled": True,
                "pause_after_request": True,
                "max_usd_per_running_hour": 0.067,
            },
            "endpoints": {
                "embedding": self.endpoint_config(QWEN, "Qwen/Qwen3-Embedding-0.6B-GGUF"),
                "multimodal": self.endpoint_config(GEMMA, "google/embeddinggemma-2"),
            },
            "disabled_endpoints": list(LEGACY),
        }
        self.enterContext(patch.object(self.switch, "management_token", return_value="fixture-token"))
        self.enterContext(patch.object(self.switch.EndpointManager, "request", side_effect=self.request))

    @staticmethod
    def endpoint_config(name, model):
        return {"name": name, "model": model, "compute_id": "fixture-cpu", "usd_per_running_hour": 0.067}

    def describe_endpoint(self, name):
        state = self.states[name]
        return {
            "name": name,
            "compute": {"id": "fixture-cpu", "scaling": {"maxReplica": 1}},
            "status": {"state": state, "readyReplica": int(state == "running")},
        }

    def request(self, suffix="", method="GET"):
        if method == "GET":
            if not suffix:
                return {"items": [self.describe_endpoint(name) for name in self.states]}
            return self.describe_endpoint(suffix.removeprefix("/"))

        self.assertEqual("POST", method)
        name, action = suffix.removeprefix("/").split("/")
        self.mutations.append((name, action))
        if action == "pause":
            if name in self.refuse_pause:
                raise self.switch.SwitchError("pausa rifiutata dalla fixture")
            self.states[name] = "paused"
        else:
            self.assertEqual("resume", action)
            self.assertTrue(all(state == "paused" for other, state in self.states.items() if other != name))
            self.states[name] = "running"
        self.assertLessEqual(list(self.states.values()).count("running"), 1)
        return self.describe_endpoint(name)

    def assert_recent_states(self, expected_target):
        audit = json.loads(self.audit_path.read_text(encoding="utf-8"))
        self.assertEqual(expected_target, audit["target"])
        ready, paused = audit["events"]
        self.assertEqual("ready", ready["event"])
        self.assertEqual({name: "running" if name == expected_target else "paused" for name in self.states}, ready["states"])
        self.assertEqual("paused_after_request", paused["event"])
        self.assertEqual(dict.fromkeys(self.states, "paused"), paused["states"])

    def test_testo_pausa_multimodale_pausa(self):
        for role, name, model in (
            ("embedding", QWEN, "Qwen/Qwen3-Embedding-0.6B-GGUF"),
            ("multimodal", GEMMA, "google/embeddinggemma-2"),
        ):
            with self.switch.active_endpoint(role, self.config) as selected:
                self.assertEqual(name, selected["name"])
                self.assertEqual(model, selected["model"])
                self.assertEqual([name], [endpoint for endpoint, state in self.states.items() if state == "running"])
            self.assert_recent_states(name)

        self.assertEqual([(QWEN, "resume"), (QWEN, "pause"), (GEMMA, "resume"), (GEMMA, "pause")], self.mutations)

    def test_errore_in_inferenza_mette_in_pausa(self):
        with self.assertRaisesRegex(RuntimeError, "errore di inferenza simulato"):
            with self.switch.active_endpoint("embedding", self.config):
                self.assertEqual("running", self.states[QWEN])
                raise RuntimeError("errore di inferenza simulato")

        self.assertEqual([(QWEN, "resume"), (QWEN, "pause")], self.mutations)
        self.assert_recent_states(QWEN)

    def test_blocca_secondo_endpoint_quando_il_primo_non_si_ferma(self):
        self.states[QWEN] = "running"
        self.refuse_pause.add(QWEN)

        with self.assertRaisesRegex(self.switch.SwitchError, "pausa rifiutata"):
            with self.switch.active_endpoint("multimodal", self.config):
                self.fail("Il secondo endpoint deve restare in pausa.")

        self.assertEqual([(QWEN, "pause")], self.mutations)
        self.assertEqual("running", self.states[QWEN])
        self.assertEqual("paused", self.states[GEMMA])


if __name__ == "__main__":
    unittest.main()
