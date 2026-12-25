"""Two ephemeral loopback substitutes, no live configuration."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from codex_team_context import local_models as m


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, obj):
        s = self.server
        s.calls.append((self.path, self.headers.get("Authorization")))
        self.send_response(s.code)
        if s.code == 302:
            self.send_header("Location", "/other")
        self.end_headers()
        self.wfile.write(json.dumps(obj).encode())

    def do_GET(self):
        self.reply(self.server.state)

    def do_POST(self):
        s = self.server
        s.body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        s.enter.set()
        s.release.wait(3)
        self.reply(s.answer)


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.h = Path(tmp.name).resolve()
        self.log = self.h / "model-usage.jsonl"
        key = self.h / "key"
        key.write_text("secret-value")
        key.chmod(0o600)
        cfg = {}
        for role in ("ceo", "liaison"):
            s = HTTPServer(("127.0.0.1", 0), Handler)
            setattr(self, role, s)
            s.code, s.state, s.calls = 200, {"active_requests": 0}, []
            s.enter, s.release = threading.Event(), threading.Event()
            s.release.set()
            s.answer = dict(model=role, choices=[dict(finish_reason="stop", message=dict(
                role="assistant", reasoning_content="hidden", content="visible"))],
                usage=dict(total_tokens=9, other="private"))
            cfg[role] = dict(port=s.server_port, model=role, alias=role, key_file=str(key))
            thread = threading.Thread(target=s.serve_forever, args=(0.01,))
            thread.start()
            self.addCleanup(s.server_close)
            self.addCleanup(thread.join)
            self.addCleanup(s.shutdown)
        self.cfg = self.h / "models.json"
        self.cfg.write_text(json.dumps(cfg))
        self.cfg.chmod(0o600)

    def call(self, role="ceo"):
        return m.chat(self.h, role, "instruction", "question", max_tokens=18)

    def test_direct(self):
        with patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:1", "no_proxy": ""}):
            self.assertEqual(self.call(), "visible")
        self.assertEqual(self.ceo.calls, [(p, "Bearer secret-value")
                         for p in ("/status", "/v1/chat/completions")])
        self.assertNotIn("tools", self.ceo.body)
        self.assertEqual(self.ceo.body["max_tokens"], 18)
        raw = self.log.read_text()
        self.assertEqual(json.loads(raw)["usage"], {"total_tokens": 9})
        self.assertEqual(self.log.stat().st_mode & 0o777, 0o600)
        self.assertNotRegex(raw, "secret|visible|hidden|private|instruction|question")

    def test_overlap(self):
        self.ceo.release.clear()
        with ThreadPoolExecutor() as pool:
            first = pool.submit(self.call)
            try:
                self.assertTrue(self.ceo.enter.wait(2))
                self.assertRaisesRegex(m.LocalModelError, "忙", self.call)
                self.assertEqual(self.call("liaison"), "visible")
            finally:
                self.ceo.release.set()
            self.assertEqual(first.result(), "visible")
        self.assertEqual(len(self.log.read_text().splitlines()), 2)

    def test_busy(self):
        self.ceo.state = {"active_requests": [1]}
        self.assertTrue(m.health(str(self.h))["ceo"]["busy"])
        self.assertRaisesRegex(m.LocalModelError, "忙", self.call)
        self.ceo.state = {"pending_requests": 0}
        self.assertRaises(m.LocalModelError, self.call)
        self.ceo.state = {"status": "ok"}
        self.assertRaises(m.LocalModelError, self.call)
        self.assertTrue(all(p == "/status" for p, _ in self.ceo.calls))

    def splash(self):
        return dict(schema_version=8, ready=True, active_requests=[],
                     requests=dict(submitted=53, completed=50, failed=3),
                     admission=dict(waiting=0, waiting_memory=0, waiting_concurrency=0,
                                    held_behind_refusal=0, restoring=0, suspended=0, draining=False),
                     scheduler=dict(queued=0, waiting_resources=0, waiting_prefix=0,
                                    prefilling=0, decoding=0, waiting_mask=0, decode_batches=21),
                     weights=dict(released=False, restoring=False, restores=2))
    def test_frontend(self):
        self.ceo.state = self.splash()
        self.ceo.state["frontend"] = dict(active=0, waiting=0)
        self.assertEqual(self.call(), "visible")
        self.ceo.calls.clear()
        for field in ("active", "waiting"):
            for value in (1, -1, False, 0.0, "0"):
                with patch.dict(self.ceo.state["frontend"], {field: value}):
                    if value == 1:
                        self.assertRaisesRegex(m.LocalModelError, "忙", self.call)
                    else:
                        self.assertRaises(m.LocalModelError, self.call)
        self.ceo.state["frontend"] = {"active": 0}
        self.assertRaises(m.LocalModelError, self.call)
        self.assertTrue(all(p == "/status" for p, _ in self.ceo.calls))

    def test_instance(self):
        name = "vendor/Example-GGUF:Q4_K"
        self.ceo.state = dict(self.splash(), instance={"model": name})
        self.ceo.answer["model"] = name
        self.assertRaises(m.LocalModelError, self.call)
        cfg = json.loads(self.cfg.read_text())
        cfg["ceo"].update(instance_model=name, alias="alt")
        self.cfg.write_text(json.dumps(cfg))
        for result in (name, "ceo", "alt"):
            self.ceo.answer["model"] = result
            self.assertEqual(self.call(), "visible")
            self.assertEqual(self.ceo.body["model"], "ceo")
        self.ceo.answer["model"] = name.lower()
        self.assertRaises(m.LocalModelError, self.call)
        self.ceo.answer["model"] = name
        with patch.object(self.ceo, "state", {"active_requests": 0}):
            self.assertRaises(m.LocalModelError, self.call)
        self.ceo.calls.clear()
        for instance in ({}, {"model": name.lower()}, {"model": "other"}):
            self.ceo.state["instance"] = instance
            self.assertRaises(m.LocalModelError, self.call)
        self.assertTrue(all(p == "/status" for p, _ in self.ceo.calls))
        self.ceo.calls.clear()
        for bad in ("", "../x", "a/b/c", "a\nb", "x"*256, None):
            cfg["ceo"]["instance_model"] = bad
            self.cfg.write_text(json.dumps(cfg))
            self.assertRaises(m.LocalModelError, self.call)
        self.assertFalse(self.ceo.calls)
        self.assertEqual(len(self.log.read_text().splitlines()), 3)

    def test_splash_v8(self):
        state = self.splash()
        self.ceo.state = state
        self.liaison.state = dict(state, active_requests=0)
        self.assertFalse(any(v["busy"] for v in m.health(self.h).values()))
        self.assertEqual(self.call(), "visible")
        self.assertEqual(self.call("liaison"), "visible")
        self.ceo.calls.clear()
        for section, overrides in [
            (state, dict(active_requests=[{}], ready=False)),
            (state["admission"], dict(waiting=1, waiting_memory=1, waiting_concurrency=1,
                                      held_behind_refusal=1, restoring=1, suspended=1, draining=True)),
            (state["scheduler"], dict(queued=1, waiting_resources=1, waiting_prefix=1,
                                      prefilling=1, decoding=1, waiting_mask=1)),
            (state["weights"], dict(restoring=True, released=True)),
        ]:
            for name, value in overrides.items():
                with self.subTest(name=name), patch.dict(section, {name: value}):
                    self.assertRaisesRegex(m.LocalModelError, "忙", self.call)
        for bad in (dict(ready=1), dict(active_requests=-1), dict(scheduler={}),
                    dict(admission=None), dict(weights={}), dict(schema_version=7)):
            with patch.dict(state, bad):
                self.assertRaises(m.LocalModelError, self.call)
        self.assertTrue(all(p == "/status" for p, _ in self.ceo.calls))

    def test_refuse(self):
        c = self.ceo.answer["choices"][0]
        for obj, field, value in [(c, "finish_reason", "length"), (c["message"], "content", ""),
                                  (c["message"], "content", "<think>hidden</think>answer"),
                                  (c["message"], "tool_calls", [1]), (self.ceo.answer, "model", "wrong")]:
            with patch.dict(obj, {field: value}):
                self.assertRaises(m.LocalModelError, self.call)
        self.assertFalse(self.log.exists())

    def test_transport(self):
        for code in (302, 500):
            self.ceo.code = code
            self.assertRaises(m.LocalModelError, self.call)
        self.assertEqual(len(self.ceo.calls), 2)
        with patch.object(m.http.client.HTTPConnection, "request", side_effect=TimeoutError("private")):
            with self.assertRaises(m.LocalModelError) as err:
                self.call()
            self.assertNotIn("private", str(err.exception))

    def test_config(self):
        self.assertRaises(m.LocalModelError, self.call, "other")
        cfg = json.loads(self.cfg.read_text())
        cfg["ceo"]["url"] = "invalid"
        self.cfg.write_text(json.dumps(cfg))
        self.assertRaises(m.LocalModelError, self.call)
        self.assertFalse(self.ceo.calls)
