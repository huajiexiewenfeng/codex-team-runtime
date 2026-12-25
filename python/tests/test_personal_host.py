"""Exercise a disposable copy of the installer with stand-in modules only."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import uuid

SOURCE = Path(__file__).resolve().parents[2]


class PersonalHost(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = Path(tmp.name).resolve()
        self.root = self.cwd / "private space"
        self.env = dict(HOME=str(self.cwd), TMPDIR=str(self.cwd), PYTHONPATH=str(self.cwd))
        src = self.cwd / "source"
        for f in ("scripts/install_personal.py", "python/src/codex_team_context/personal_host.py",
                  "skills/ceo-session/SKILL.md", "skills/liaison-session/SKILL.md",
                  "skills/personal-wiki/SKILL.md"):
            (src / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / f, src / f)
        lib = src / "python/src/codex_team_context"
        (lib / "personal_wiki.py").write_text("""
def handle(root, actor, request):
    assert root.name == "data" and root.stat().st_mode & 0o777 == 0o700
    if request.get("q") == "bad":
        raise ValueError("confidential")
    if request.get("op") == "get":
        if request["id"] == "review":
            return dict(ok=True, status="needs_review", revision=2)
        return dict(ok=False, error=request["id"], body="confidential")
    return dict(ok=True, seen=actor, req=request)
""")
        (lib / "local_models.py").write_text("""
class LocalModelError(Exception): pass
def chat(home, role, system, prompt):
    assert home.name == "models" and system
    with (home / "calls").open("a") as log:
        print(role, file=log)
    if prompt == "busy":
        raise LocalModelError("本地模型忙，本次让路")
    if prompt == "near":
        raise LocalModelError("本地模型忙，本次让路 confidential")
    if prompt == "other":
        raise RuntimeError("本地模型忙，本次让路")
    return role + "-answer"
""")
        (self.cwd / "codex_team_context").mkdir()
        (self.cwd / "codex_team_context/__init__.py").write_text("raise RuntimeError()")
        models = self.cwd / "models"
        models.mkdir(mode=0o700)
        (models / "models.json").write_text("fake")
        (models / "models.json").chmod(0o600)
        self.ids = {r: str(uuid.uuid4()) for r in ("ceo", "liaison", "manager")}
        self.cmd = ["/usr/bin/python3", "-IB", str(src / "scripts/install_personal.py"),
                    "--root", str(self.root), "--models", str(models)]
        for r, t in self.ids.items():
            self.cmd.extend(["--" + r, t])

    def execute(self, cmd, data="", role=None):
        env = self.env.copy()
        if role:
            env["CODEX_THREAD_ID"] = self.ids.get(role, role)
        return subprocess.run(cmd, cwd=self.cwd, input=data, text=True, env=env,
                              capture_output=True, timeout=10)

    def install(self):
        p = self.execute(self.cmd)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.root / "models.json").exists())

    def call(self, role, req, ok=True, args=()):
        p = self.execute([str(self.root / "bin/wiki"), *args],
                         req if isinstance(req, str) else json.dumps(req), role)
        self.assertEqual(p.stderr, "")
        self.assertNotIn("confidential", p.stdout)
        self.assertEqual(p.returncode, 0 if ok else 1, p.stdout)
        self.assertIs(json.loads(p.stdout)["ok"], ok)
        return json.loads(p.stdout)

    def test_binding(self):
        self.install()
        for role in self.ids:
            self.assertEqual(self.call(role, dict(op="status")), dict(ok=True, actor=role))
            req = dict(op="find", q="示例")
            self.assertEqual(self.call(role, req), dict(ok=True, seen=role, req=req))
        for role in (None, str(uuid.uuid4())):
            self.call(role, dict(op="status"), False)
        self.call("manager", dict(op="status"), False, ("--role", "ceo"))
        self.call("liaison", dict(op="find", actor="ceo"), False)
        self.call("liaison", dict(op="find", q="bad"), False)
        self.call("liaison", '{"op":"find","op":"status"}', False)
        (self.root / "binding.json").chmod(0o644)
        self.call("manager", dict(op="status"), False)

    def test_local(self):
        self.install()
        req = dict(op="local", prompt="hello")
        for role in ("ceo", "liaison"):
            result = self.call(role, req)
            self.assertEqual(result["candidate"], role + "-answer")
            self.assertEqual(result["answer_sha256"],
                             hashlib.sha256(result["candidate"].encode()).hexdigest())
            self.assertGreater(result["elapsed_ns"], 0)
            self.call(role, dict(req, model="other"), False)
            self.call(role, dict(req, prompt="busy"), False)
        self.call("manager", req, False)
        self.assertEqual(list((self.root / "data").iterdir()), [])

    def test_local_codes(self):
        self.install()
        for prompt, code in (("busy", "local_busy"), ("near", "local_unavailable"),
                             ("other", "local_unavailable")):
            result = self.call("liaison", dict(op="local", prompt=prompt), False)
            self.assertEqual(result, dict(ok=False, error=code))
        self.assertEqual((self.cwd / "models/calls").read_text().splitlines(), ["liaison"] * 3)

    def test_wiki_codes(self):
        self.install()
        req = dict(op="get", scope="team")
        for code in ("not_found", "conflict", "withdrawn", "unavailable"):
            result = self.call("ceo", dict(req, id=code), False)
            self.assertEqual(result, dict(ok=False, error=code))
        for code in ("denied", "owner", "conflict confidential", "unsafe_path", ["withdrawn"]):
            result = self.call("liaison", dict(req, id=code), False)
            self.assertEqual(result, dict(ok=False, error="wiki_rejected"))
        self.assertEqual(self.call("manager", dict(req, id="review")),
                         dict(ok=True, status="needs_review", revision=2))

    def test_exclusive(self):
        for bad in ("invalid", self.ids["ceo"]):
            self.assertNotEqual(self.execute(self.cmd[:-1] + [bad]).returncode, 0)
            self.assertFalse(self.root.exists())
        self.install()
        cfg = self.root / "binding.json"
        self.assertEqual(cfg.stat().st_mode & 0o777, 0o600)
        before = cfg.read_bytes()
        self.assertNotEqual(self.execute(self.cmd[:-1] + [str(uuid.uuid4())]).returncode, 0)
        self.assertEqual(cfg.read_bytes(), before)
