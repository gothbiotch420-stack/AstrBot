import io
import json
import runpy
import time
import unittest
from pathlib import Path
from unittest.mock import Mock


class OwnerChat(unittest.TestCase):
    def setUp(self):
        app = runpy.run_path(str(Path(__file__).with_name("start-preview.py")))
        self.handler = object.__new__(app["Preview"])
        self.ns = app["generate"].__globals__
        self.ns.update(READY=True, moderation=lambda: {"global": False},
                       credit_rpc=Mock(side_effect=AssertionError("Unexpected RPC")),
                       model_completion=Mock(side_effect=AssertionError("Unexpected provider call")))
        self.handler.authorized = lambda: True
        self.handler.path = "/chat"
        self.handler.js = lambda status, body: (status, body)

    def send(self, mode="device", message="tell me a joke about cats"):
        payload = json.dumps(dict(mode=mode, messages=[dict(role="user", content=message)])).encode()
        self.handler.rfile = io.BytesIO(payload)
        self.handler.headers = {"Content-Length": str(len(payload)), "Content-Type": "application/json",
                                "Origin": "https://kishin-ai.onrender.com"}
        return self.handler.do_POST()

    def test_preview_at_zero_and_live_at_zero(self):
        self.ns["calls"] = [time.time()] * self.ns["MODEL_ATTEMPT_LIMIT"]
        self.assertIn("Kishin", self.send()[1]["guidance"])
        self.assertIn("reply", self.send(message="stop teasing")[1])
        self.assertEqual(self.send("live")[0], 503)
        self.ns["model_completion"].assert_not_called()

    def test_owner_only(self):
        self.assertEqual(self.send("other")[0], 400)
        self.handler.authorized = lambda: False
        for mode in ("device", "live"):
            self.assertEqual(self.send(mode)[0], 403)

    def test_owner_back_to_back_only(self):
        self.ns.update(conversational_route=lambda *args: True,
                       conversational_reply=lambda *args: "hello")
        for _ in range(2):
            self.assertEqual(self.send("live"), (200, {"reply": "hello"}))
        with self.assertRaisesRegex(self.ns["ModelAllowanceExhausted"], "wait briefly"):
            self.ns["generate"]([{"role": "user", "content": "hello there"}])
        self.assertEqual(len(self.ns["calls"]), 2)
