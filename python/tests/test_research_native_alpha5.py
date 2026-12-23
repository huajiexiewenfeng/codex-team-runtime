"""Offline alpha profile tests. Synthetic stdio only, never execute Codex."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_research_native as base
from test_research_native_abnormal import account_failure
from codex_team_context import discovery as ds, research_native as native, research_native_wire as wire


def alpha():
    fake = base.Fake()
    fake.start["thread"]["cliVersion"] = "0.180.0-alpha.5"
    fake.events[0]["result"]["userAgent"] = "rate_audit/0.180.0-alpha.5 (synthetic)"
    return fake


def probe():
    f = alpha()
    f.events = f.events[:4]
    return f


class Protocol(unittest.TestCase):
    def test_pinned_identity(self):
        self.assertEqual(wire.ALPHA_SHA, "c68f403062f1cba98f8ea05f9162a318b3adc9097001ebf02ed71a58e5c42b36")
        with patch.object(wire, "_file_hash") as sha, patch.object(subprocess, "run") as verify:
            sha.return_value = "0"*64
            self.assertRaises(ds.Denied, wire.alpha_hash)
            verify.assert_not_called()
            sha.return_value = wire.ALPHA_SHA
            self.assertRaises(ds.Denied, wire.binary_hash)
            verify.return_value.returncode = 1
            self.assertRaises(ds.Denied, wire.alpha_hash)
            verify.return_value.returncode = 0
            self.assertEqual(wire.alpha_hash(), wire.ALPHA_SHA)
            args = verify.call_args.args[0]
            self.assertEqual(args[:3], ["/usr/bin/codesign", "--verify", "--strict"])
            self.assertIn("OpenAI OpCo, LLC (2DC432GLL2)", args[3])
            self.assertEqual(args[4], str(wire.CLI))
            self.assertEqual(verify.call_args.kwargs["env"], {})
            sha.side_effect = [wire.ALPHA_SHA, "1"*64]
            self.assertRaises(ds.Denied, wire.alpha_hash)

    def test_no_extra_outbound(self):
        f = probe()
        f.events.insert(2, base.routing())
        f.events.append(dict(method="skills/changed", params={}))
        result = wire.preflight(f, "/sample")
        self.assertEqual(result, dict(status="verified", version=wire.ALPHA_VERSION,
                                      isolated=True, turnStarted=False))
        self.assertEqual([m["method"] for m in f.sent], ["initialize", "initialized", "thread/start"])
        self.assertEqual(f.sent[-1]["params"], wire.start("/sample"))
        for key in ("environments", "dynamicTools", "selectedCapabilityRoots"):
            self.assertEqual(f.sent[-1]["params"][key], [])
        self.assertFalse(f.sent[-1]["params"]["allowProviderModelFallback"])

    def test_reject_drift(self):
        for change in (dict(cliVersion="0.179.0"), dict(tools=["shell"]), dict(environments=["x"]),
                       dict(model="other"), dict(ephemeral=False), dict(instructionSources=["x"])):
            f = probe()
            f.start["thread"].update(change)
            self.assertRaises(ds.Denied, wire.preflight, f, "/sample")
        f = probe()
        f.events.append(dict(id=5, method="tool/call", params={}))
        self.assertRaises(ds.Denied, wire.preflight, f, "/sample")
        self.assertRaises(ds.Denied, wire.preflight, base.Fake(), "/sample")
        self.assertRaises(ds.Denied, alpha().exchange)

    def test_real_empty_env_pipe(self):
        script = """
import json,sys
events = json.loads(sys.argv[1])
for method,n in zip(('initialize','initialized','thread/start'),(1,1,2)):
    assert json.loads(sys.stdin.readline())['method']==method
    for _ in range(n):
        print(json.dumps(events.pop(0)),flush=True)
assert sys.stdin.read()==''
"""
        with subprocess.Popen([sys.executable, "-IBS", "-c", script, json.dumps(probe().events)],
                              env={}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0) as child:
            import time
            io = wire.Wire(child, time.monotonic()+8, probe_only=True)
            self.assertFalse(wire.preflight(io, "/sample")["turnStarted"])
            self.assertRaises(ds.Denied, io.send, dict(method="turn/start"))


@unittest.skipUnless(base.MAC, "Mac synthetic sealed domain")
class Domain(unittest.TestCase):
    def make(self, name, new):
        root = Path(self.temp.name).resolve()/name
        reg = root/"registry.json"
        self.addCleanup(lambda: reg.exists() and os.chflags(reg, reg.stat().st_flags & ~stat.UF_IMMUTABLE))
        return root, base.prepare(root, base.sample(), alpha5=new)["attempt"]

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.fake = alpha()

        @contextmanager
        def server(cli, seconds, *, alpha5=False, probe_only=False):
            self.assertEqual(probe_only, seconds == 30)
            self.assertTrue(alpha5)
            self.assertEqual(cli, wire.ALPHA_SHA)
            yield self.fake, "/sample"

        for key, value in (("official", server), ("alpha_hash", lambda: wire.ALPHA_SHA),
                           ("binary_hash", lambda: "a"*64)):
            mock = patch.object(wire, key, value)
            mock.start()
            self.addCleanup(mock.stop)
        self.root, self.attempt = self.make("fresh", True)
        self.c = native.Native(self.root, alpha5=True)
        self.confirm = "--authorize-one="+self.do("inspect")["confirm"]

    def do(self, method, ticket=None):
        return native.command(self.root, method, self.attempt, ticket, alpha5=True)

    def child(self, method, flag=True):
        argv = [sys.executable, "-BS", "-m", "codex_team_context.research_native"]
        if flag:
            argv.append("--mac-alpha5")
        return subprocess.run(argv+[str(self.root), method, self.attempt], cwd=base.ROOT,
                              capture_output=True, env=dict(PATH=os.environ["PATH"], PYTHONPATH="python/src",
                                                           CODEX_VERSION=wire.ALPHA_VERSION), timeout=15)

    def test_closed_loop(self):
        self.fake = probe()
        before = self.c.db.read_bytes()
        self.assertFalse(self.do("preflight")["turnStarted"])
        self.assertEqual(self.c.db.read_bytes(), before)
        self.assertFalse(self.c.once.exists())
        self.assertEqual(self.child("status", False).returncode, 2)
        self.fake = alpha()
        self.assertEqual(self.do("send-once", self.confirm)["phase"], "received")
        self.assertRaises(ds.Denied, self.do, "send-once", self.confirm)
        self.assertEqual(len(self.fake.sent), 4)
        settled = json.loads(self.child("collect").stdout)
        self.assertEqual(settled["phase"], "settled")
        self.assertEqual(settled, self.do("collect"))
        self.assertEqual((settled["tokens"], settled["fee"]), (150, "unknown"))
        self.assertTrue(self.do("output")["audit"]["verified"])
        base.revoke(self.root, alpha5=True)
        self.assertRaises(ds.Denied, self.do, "output")
        self.do("draining")
        self.assertEqual(self.do("retired")["available"], 2)

    def test_separate_approvals(self):
        old, a = self.make("legacy", False)
        ticket = "--authorize-one="+native.command(old, "inspect", a)["confirm"]
        self.assertRaises(ds.Denied, native.command, old, "status", a, alpha5=True)
        self.assertRaises(ds.Denied, native.command, self.root, "status", self.attempt)
        self.assertRaises(ds.Denied, base.revoke, self.root)
        self.assertRaises(ds.Denied, self.do, "send-once", ticket)
        self.assertRaises(ds.Denied, native.command, old, "send-once", a, self.confirm)
        self.assertRaises(ds.Denied, native.Native, self.root, alpha5="yes")
        self.assertFalse(self.fake.sent)
        self.assertEqual(self.do("status")["phase"], "send_intent")

    def test_unknown_and_rollback(self):
        raw = self.c.db.read_bytes()
        self.fake.events = self.fake.events[:5]
        self.assertRaises(ds.Denied, self.do, "send-once", self.confirm)
        self.assertEqual(self.do("collect")["phase"], "unknown")
        self.assertRaises(ds.Denied, self.do, "send-once", self.confirm)
        self.c.db.write_bytes(raw)
        self.assertRaises(ds.Denied, self.do, "send-once", self.confirm)
        self.assertEqual(len(self.fake.sent), 4)

    def test_receipt_conflict(self):
        self.do("send-once", self.confirm)
        with self.c.locked() as (_, fd):
            s = self.c.account()
            s["native"][self.attempt]["host"]["version"] = wire.VERSION
            ds.save(self.c.db, fd, s, lambda: None)
        self.assertRaises(ds.Denied, self.do, "collect")

    def test_failed_usage_only(self):
        account_failure(self.fake)
        self.assertEqual(self.do("send-once", self.confirm)["consumed"], "failed")
        self.assertEqual(self.do("collect")["tokens"], 150)
        self.assertRaises(ds.Denied, self.do, "output")

    def test_frozen_rows(self):
        path = self.root/"package"
        package = json.loads(path.read_bytes())
        package["rows"][0]["value"] = "tool"
        path.write_text(json.dumps(package))
        self.assertRaises(ds.Denied, self.do, "preflight")
        self.assertRaises(ds.Denied, self.do, "send-once", self.confirm)
        self.assertFalse(self.fake.sent)
