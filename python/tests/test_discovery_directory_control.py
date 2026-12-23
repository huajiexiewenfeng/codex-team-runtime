"""Initial grant recovery depends on the authoritative directory, not elapsed time."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import unittest

from codex_team_context import discovery

if __package__:
    from .test_discovery_front import Linked
else:
    from test_discovery_front import Linked


# Keep the fault local to the first interpreter. Run the real save and validation.
INTERRUPT = """
from pathlib import Path
import sys
from codex_team_context import discovery_front as front

save = front.ds.save
def change_config(*args):
    Path(sys.argv[1]).write_bytes(b'{}')
    return save(*args)

front.ds.save = change_config
raise SystemExit(front.main())
"""


class TestDirectoryControl(unittest.TestCase):
    def test_initial_grant_retry_directory_control(self):
        for branch in ("absent", "private-empty"):
            with self.subTest(directory=branch), Linked() as f:
                config = f.root / "operator.json"
                original = discovery.encode(f.config)
                request = discovery.encode(f.grant)
                directory = f.control.parent
                business = {path: path.read_bytes() for path in (f.registry, f.state)}

                def invoke(first=False, history=False):
                    cfg = discovery.encode(dict(f.config, epoch=1)) if history else original
                    config.write_bytes(cfg)
                    config.chmod(0o600)
                    entry = ["-c", INTERRUPT] if first else ["-m", "codex_team_context.discovery_front"]
                    result = subprocess.run(
                        [sys.executable, "-B", *entry, str(config), "history" if history else "grant"],
                        input=b"{}" if history else request, capture_output=True, timeout=30,
                        cwd=f.root, env={"HOME": str(f.root), "TMPDIR": str(f.root),
                                         "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
                    )
                    for path, raw in business.items():
                        self.assertEqual(path.read_bytes(), raw, path.name)
                    self.assertEqual(config.read_bytes(), b"{}" if first else cfg)
                    self.assertIn(result.returncode, (0, 2), result.stderr)
                    return result.returncode, json.loads(result.stdout)

                self.assertEqual(invoke(first=True), (2, {"error": "snapshot changed"}))
                self.assertFalse(os.path.lexists(directory))
                occupied = (2, {"error": "existing team namespace"})
                if branch == "private-empty":
                    directory.mkdir(mode=0o700)
                    before = directory.lstat()
                    self.assertEqual(stat.S_IMODE(before.st_mode), 0o700)
                    for history in (False, True):
                        result = invoke(history=history)
                        if history:
                            self.assertEqual(result[0], 2)
                            self.assertIn("error", result[1])
                        else:
                            self.assertEqual(result, occupied)
                        after = directory.lstat()
                        self.assertTrue(os.path.samestat(before, after))
                        self.assertEqual(after.st_mode, before.st_mode)
                        self.assertEqual(list(directory.iterdir()), [])
                    continue

                expected = dict(status="active", epoch=1, goalHash=discovery.digest(f.grant["goal"]))
                self.assertEqual(invoke(), (0, expected))
                committed = f.control.read_bytes()
                doc = json.loads(committed)
                state = doc["state"]
                self.assertEqual(doc["checksum"], discovery.digest(state))
                self.assertEqual(state["confirmations"], [f.grant["confirmation"]])
                self.assertEqual(len(state["epochs"]), 1)
                self.assertEqual(len(state["audit"]), 1)
                grant = state["audit"][0]
                self.assertEqual((grant["method"], grant["epoch"]), ("grant", 1))
                self.assertEqual(grant["requestHash"], discovery.digest(f.grant))
                self.assertEqual(grant["grantHash"], discovery.digest(state["authority"]))
                self.assertEqual(invoke(), occupied)
                self.assertEqual(f.control.read_bytes(), committed)
                code, history = invoke(history=True)
                self.assertEqual((code, history["status"], history["epoch"]), (0, "active", 1))
                self.assertEqual(history["goal"], f.grant["goal"])
                self.assertEqual(f.control.read_bytes(), committed)
