"""Run with Python 3.11+ on both macOS and Windows."""
import json
import re
import runpy
import shutil
import subprocess
import tempfile
import unittest
import tomllib
from pathlib import Path


installer = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/install-local.py"))
configure = installer["configure_hooks"]
replace = installer["replace_hooks"]
node = Path(shutil.which("node")).resolve(strict=True)


class MessageGuard(unittest.TestCase):
    def test_windows_line_endings_on_upgrade(self):
        with tempfile.TemporaryDirectory(prefix="团队 runtime ") as tmp:
            root = Path(tmp)
            registry = root / "registry.json"
            registry.touch()
            config = b'model = "gpt-6.3-astra"\nmodel_reasoning_effort = "xhigh"\n'
            previous, _ = installer["configure"](config, root / "python", node, root, registry)
            crlf = previous.replace(b"\n", b"\r\n")
            updated, actual = installer["configure"](crlf, root / "python", node, root, registry)
            self.assertEqual(actual, registry)
            self.assertEqual(updated, crlf)
            self.assertEqual(tomllib.loads(updated.decode())["model_reasoning_effort"], "xhigh")

    def test_native_command(self):
        entry, = json.loads(configure(b"", node))["hooks"]["PreToolUse"]
        self.assertIsNone(re.search(entry["matcher"], "mcp__codex_app__create_thread"))
        self.assertIsNone(re.search(entry["matcher"], "mcp__other__send_message_to_thread"))
        for name in ("mcp__codex_app__send_message_to_thread", "codex_app.send_message_to_thread",
                     "send_message_to_thread"):
            self.assertRegex(name, entry["matcher"])
        for extra in ({}, {"model": "gpt-6.1-sol", "thinking": "minimal"},
                      {"thinking": None}, {"reasoning_effort": "low", "futureOption": True}):
            expected = {"threadId": "manager", "prompt": "交付\n保留 model、thinking 原文"}
            if "model" in extra:
                expected["hostId"] = "local"
            event = {"tool_name": "mcp__codex_app__send_message_to_thread",
                     "tool_input": {**expected, **extra}}
            output = subprocess.check_output(entry["hooks"][0]["command"], shell=True,
                                             input=json.dumps(event).encode(), timeout=10)
            if extra:
                self.assertEqual(json.loads(output)["hookSpecificOutput"], {
                    "hookEventName": "PreToolUse", "permissionDecision": "allow",
                    "updatedInput": expected,
                })
            else:
                self.assertEqual(output, b"")

    def test_preserves_other_hooks_and_is_idempotent(self):
        existing = {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo ok"}]}
        original = json.dumps({"hooks": {"PreToolUse": [existing], "Stop": []}}).encode()
        updated = configure(original, node)
        self.assertEqual(configure(updated, node), updated)
        hooks = json.loads(updated)["hooks"]
        self.assertEqual(hooks["PreToolUse"][0], existing)
        self.assertEqual(len(hooks["PreToolUse"]), 2)
        self.assertEqual(hooks["Stop"], [])
        with self.assertRaises(ValueError):
            configure(b'{"hooks":{"PreToolUse":{}}}', node)
        with self.assertRaises(ValueError):
            configure(b'{', node)

    def test_stale_install_and_rollback(self):
        with tempfile.TemporaryDirectory(prefix="团队 hooks ") as tmp:
            path = Path(tmp) / "hooks.json"
            updated = configure(b"", node)
            replace(path, b"", updated)
            with self.assertRaises(ValueError):
                replace(path, b"", b"{}")
            self.assertEqual(path.read_bytes(), updated)
            replace(path, updated, None)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
