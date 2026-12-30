"""Exercise the real HTTP dispatcher in a local, synthetic server."""
import json
import runpy
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch


class RequestConcurrency(unittest.TestCase):
    def test_health_signup_and_signed_callback_lane_do_not_wait_for_application_post(self):
        app = runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        handler = app["Preview"]
        started = threading.Event()
        release = threading.Event()
        second_started = threading.Event()
        calls = []

        def slow_application(self):
            calls.append(self.path)
            if self.path == "/chat":
                started.set()
                if not release.wait(5):
                    raise RuntimeError("test did not release app request")
            else:
                second_started.set()
            self.js(200, {"ok": True})

        def request(method, path, data=None):
            req = urllib.request.Request(base + path, method=method, data=data,
                                         headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=4) as response:
                    return response.status, response.read()
            except urllib.error.HTTPError as exc:
                return exc.code, exc.read()

        with (patch.object(handler, "application_post", slow_application),
              patch.dict(handler.do_GET.__globals__, {"public_signup_ready": lambda: True,
                         "os": Mock(wraps=app["os"], environ={"KISHIN_SIGNUP_TURNSTILE_SITE_KEY": "fixture"})}),
              patch("square_checkout_service.reconcile", return_value={"status": "ignored"}) as reconcile,
              app["PreviewServer"](("127.0.0.1", 0), handler) as server):
            base = f"http://127.0.0.1:{server.server_port}"
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    first = pool.submit(request, "POST", "/chat", b"{}")
                    try:
                        self.assertTrue(started.wait(2))
                        second = pool.submit(request, "POST", "/preview-api", b"{}")
                        self.assertEqual(request("GET", "/health"), (200, b"OK"))
                        status, page = request("GET", "/join")
                        self.assertEqual(status, 200)
                        self.assertIn(b"fixture", page)
                        self.assertEqual(request("POST", "/webhooks/square", b'{}'),
                                         (200, json.dumps({"status": "ignored"}).encode()))
                        reconcile.assert_called_once()
                        self.assertFalse(second_started.is_set())
                    finally:
                        release.set()
                    self.assertEqual(first.result()[0], 200)
                    self.assertEqual(second.result()[0], 200)
                self.assertEqual(calls, ["/chat", "/preview-api"])
            finally:
                release.set()
                server.shutdown()
                thread.join(2)
