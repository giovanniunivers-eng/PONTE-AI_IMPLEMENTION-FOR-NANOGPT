"""Regression tests: authentication, request bounds and real child processes."""
import os
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.bridge_server import MAX_BODY_BYTES, MAX_OUTPUT_BYTES, Settings, create_app


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.workspace = Path(self.directory.name)
        self.token = "test-only-token-" + "x" * 40
        self.extension_id = "a" * 32
        self.settings = Settings(self.extension_id, self.workspace, self.token)
        self.app = create_app(self.settings)
        self.client = TestClient(self.app, base_url="http://127.0.0.1:8000")
        self.client.__enter__()
        self.auth = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.directory.cleanup()

    def payload(self, code="print('ok')", **updates):
        data = {"request_id": str(uuid.uuid4()), "language": "python", "code": code, "timeout_seconds": 5}
        data.update(updates)
        return data

    def submit(self, data):
        response = self.client.post("/jobs", json=data, headers=self.auth)
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()

    def done(self, job_id, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            response = self.client.get(f"/jobs/{job_id}", headers=self.auth)
            self.assertEqual(response.status_code, 200)
            job = response.json()
            if job["status"] in {"completed", "cancelled", "failed"}:
                return job
            time.sleep(0.025)
        self.fail("Il job non ha terminato entro il limite del test.")

    def test_every_application_endpoint_requires_token(self):
        identifier = str(uuid.uuid4())
        for method, path in [("get", "/health"), ("post", "/jobs"), ("get", f"/jobs/{identifier}"),
                             ("post", f"/jobs/{identifier}/cancel")]:
            self.assertEqual(getattr(self.client, method)(path).status_code, 401)
        self.assertEqual(self.client.get("/health", headers={"Authorization": "Bearer wrong"}).status_code, 401)

    def test_health_no_cache_and_no_public_schema(self):
        response = self.client.get("/health", headers=self.auth)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["languages"], ["python"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn(self.token, response.text)
        self.assertEqual(self.client.get("/openapi.json", headers=self.auth).status_code, 404)

    def test_actual_origin_and_host_checks(self):
        for origin in ("https://example.invalid", "null", "chrome-extension://" + "b" * 32, ""):
            response = self.client.get("/health", headers={**self.auth, "Origin": origin})
            self.assertEqual(response.status_code, 403)
        response = self.client.get("/health", headers={**self.auth, "Origin": self.settings.origin})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], self.settings.origin)
        self.assertNotIn("access-control-allow-credentials", response.headers)
        for host in ("attacker.invalid:8000", "localhost:8000", "127.0.0.1.evil.invalid", "127.0.0.1:9000"):
            self.assertEqual(self.client.get("/health", headers={**self.auth, "Host": host}).status_code, 400)

    def test_preflight_only_exact_extension(self):
        headers = {"Origin": self.settings.origin, "Access-Control-Request-Method": "POST",
                   "Access-Control-Request-Headers": "Authorization, Content-Type"}
        response = self.client.options("/jobs", headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], self.settings.origin)
        self.assertEqual(self.client.options("/jobs", headers={**headers, "Origin": "https://evil.invalid"}).status_code, 403)
        self.assertEqual(self.client.options("/jobs", headers={**headers, "Access-Control-Request-Method": "DELETE"}).status_code, 400)

    def test_body_and_content_type_limits(self):
        self.assertEqual(self.client.post("/jobs", content="{}", headers=self.auth).status_code, 415)
        self.assertEqual(self.client.post("/jobs", content=" " * (MAX_BODY_BYTES + 1),
                                         headers={**self.auth, "Content-Type": "application/json"}).status_code, 413)
        # Omit Content-Length to exercise incremental/chunked accounting too.
        chunks = iter([b"x" * 65536, b"y" * 65536, b"z"])
        response = self.client.post("/jobs", content=chunks, headers={**self.auth, "Content-Type": "application/json"})
        self.assertEqual(response.status_code, 413)

    def test_validation_and_disabled_shells(self):
        for changes in ({"timeout_seconds": 0}, {"timeout_seconds": 121}, {"timeout_seconds": True},
                        {"timeout_seconds": "3"}, {"code": " "}, {"code": "x" * 65537}, {"code": "\x00"},
                        {"request_id": "not-a-uuid"}, {"unexpected": 1}, {"language": "javascript"},
                        {"language": "bash"}, {"language": "powershell"}):
            with self.subTest(changes=changes.keys()):
                response = self.client.post("/jobs", json=self.payload(**changes), headers=self.auth)
                self.assertEqual(response.status_code, 422, response.text)

    def test_execution_output_stderr_exit_status_and_workspace(self):
        payload = self.payload("import os,sys\nprint(os.getcwd())\nprint('diagnostic',file=sys.stderr)\nsys.exit(7)")
        job = self.done(self.submit(payload)["job_id"])
        self.assertEqual(job["status"], "completed")
        self.assertEqual(job["result"]["returncode"], 7)
        self.assertFalse(job["result"]["success"])
        self.assertIn(str(self.workspace), job["result"]["stdout"])
        self.assertEqual(job["result"]["stderr"], "diagnostic\n")

    def test_duplicate_is_not_executed_twice_and_conflict_rejected(self):
        payload = self.payload("from pathlib import Path\nimport time\np=Path('count.txt')\np.write_text(str(int(p.read_text())+1) if p.exists() else '1')\ntime.sleep(.3)\nprint('once')")
        first = self.submit(payload)
        second = self.submit(payload)
        self.assertEqual(first["job_id"], second["job_id"])
        self.assertEqual(self.client.post("/jobs", json={**payload, "code": "print('different')"}, headers=self.auth).status_code, 409)
        completed = self.done(first["job_id"])
        self.assertTrue(completed["result"]["success"])
        self.assertEqual(self.submit(payload)["result"], completed["result"])
        self.assertEqual((self.workspace / "count.txt").read_text(), "1")

    def test_only_one_job_at_a_time_and_cancel(self):
        job = self.submit(self.payload("import time\nfrom pathlib import Path\nPath('started.txt').touch()\ntime.sleep(30)", timeout_seconds=30))
        deadline = time.monotonic() + 3
        while not (self.workspace / "started.txt").exists() and time.monotonic() < deadline:
            time.sleep(0.025)
        self.assertTrue((self.workspace / "started.txt").exists(), "Il processo del test non è partito.")
        response = self.client.post("/jobs", json=self.payload(), headers=self.auth)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(self.client.post(f"/jobs/{job['job_id']}/cancel", json={}, headers=self.auth).status_code, 200)
        done = self.done(job["job_id"])
        self.assertEqual(done["status"], "cancelled")
        self.assertTrue(done["result"]["cancelled"])
        self.assertFalse(done["result"]["success"])

    def test_timeout_and_partial_output(self):
        job = self.done(self.submit(self.payload("import time\nprint('partial',flush=True)\ntime.sleep(30)", timeout_seconds=1))["job_id"])
        self.assertTrue(job["result"]["timed_out"])
        self.assertFalse(job["result"]["success"])
        self.assertEqual(job["result"]["stdout"], "partial\n")
        self.assertLess(job["result"]["duration_ms"], 7000)

    def test_combined_output_bound_does_not_deadlock(self):
        code = "import sys\nsys.stdout.write('A'*500000)\nsys.stderr.write('B'*500000)"
        job = self.done(self.submit(self.payload(code))["job_id"])
        result = job["result"]
        self.assertTrue(result["success"])
        self.assertTrue(result["output_truncated"])
        self.assertEqual(len(result["stdout"].encode()) + len(result["stderr"].encode()), MAX_OUTPUT_BYTES)

    def test_parent_secret_environment_not_inherited(self):
        with patch.dict(os.environ, {"OMNIBRIDGE_TEST_SECRET": "must-not-reach-child"}):
            job = self.done(self.submit(self.payload("import os\nprint(os.environ.get('OMNIBRIDGE_TEST_SECRET','absent'))"))["job_id"])
        self.assertTrue(job["result"]["success"])
        self.assertEqual(job["result"]["stdout"], "absent\n")

    @unittest.skipIf(os.name == "nt", "Il cleanup POSIX dei discendenti usa process groups.")
    def test_normal_parent_exit_cleans_up_inherited_process_group(self):
        code = "import subprocess,sys\nsubprocess.Popen([sys.executable,'-c','import time; time.sleep(30)'])\nprint('parent finished')"
        result = self.done(self.submit(self.payload(code))["job_id"])["result"]
        self.assertTrue(result["success"], result)
        self.assertEqual(result["stdout"], "parent finished\n")
        self.assertLess(result["duration_ms"], 5000)

    @unittest.skipIf(os.name == "nt", "Questo test inietta un errore nella terminazione POSIX.")
    def test_cleanup_exception_keeps_job_status_and_stops_new_admission(self):
        with patch("server.bridge_server.stop_process_tree", side_effect=PermissionError("injected cleanup error")):
            job = self.done(self.submit(self.payload("import time\ntime.sleep(30)", timeout_seconds=1))["job_id"])
        self.assertEqual(job["status"], "failed")
        self.assertFalse(job["result"]["success"])
        self.assertIn("Pulizia", job["result"]["error"])
        self.assertIsNone(self.app.state.manager.active)
        self.assertEqual(self.client.post("/jobs", json=self.payload(), headers=self.auth).status_code, 503)

    @unittest.skipUnless(os.name == "nt", "Richiede le API native Job Object di Windows.")
    def test_windows_job_kills_child_with_redirected_stdio_after_parent_exit(self):
        code = ("import subprocess,sys\nfrom pathlib import Path\n"
                "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)'],"
                "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)\n"
                "Path('child.pid').write_text(str(child.pid))\nprint('parent finished')")
        result = self.done(self.submit(self.payload(code))["job_id"])["result"]
        self.assertTrue(result["success"], result)
        import ctypes
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int32, ctypes.c_uint32]
        api.OpenProcess.restype = ctypes.c_void_p
        api.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        api.GetExitCodeProcess.restype = ctypes.c_int32
        api.CloseHandle.argtypes = [ctypes.c_void_p]
        api.CloseHandle.restype = ctypes.c_int32
        handle = api.OpenProcess(0x1000, False, int((self.workspace / "child.pid").read_text()))
        if handle:
            try:
                code = ctypes.c_uint32()
                self.assertTrue(api.GetExitCodeProcess(handle, ctypes.byref(code)))
                self.assertNotEqual(code.value, 259, "Il figlio non deve rimanere STILL_ACTIVE.")
            finally:
                api.CloseHandle(handle)

    def test_unknown_job_is_404(self):
        identifier = str(uuid.uuid4())
        self.assertEqual(self.client.get(f"/jobs/{identifier}", headers=self.auth).status_code, 404)
        self.assertEqual(self.client.post(f"/jobs/{identifier}/cancel", json={}, headers=self.auth).status_code, 404)

    def test_registry_full_does_not_forget_old_request_ids(self):
        original = self.payload()
        completed = self.done(self.submit(original)["job_id"])
        with patch("server.bridge_server.MAX_JOBS", 1):
            self.assertEqual(self.client.post("/jobs", json=self.payload(), headers=self.auth).status_code, 503)
            self.assertEqual(self.submit(original)["result"], completed["result"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
