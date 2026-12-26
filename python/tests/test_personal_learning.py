"""Isolated staging and process tests. No launchctl, HID or real model."""
import fcntl
import hashlib
import json
from pathlib import Path
import plistlib
import runpy
import shutil
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[2]


class Learning(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "learning"
        self.models = self.base / "models"
        self.models.mkdir(mode=0o700)
        for rel in ("scripts/install_learning.py", "python/src/codex_team_context/personal_learning.py"):
            (self.base / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / rel, self.base / rel)
        (self.base / rel).with_name("local_models.py").write_text("""
class LocalModelError(Exception): pass
def chat(home, actor, system, prompt, max_tokens):
    assert actor == "ceo" and home.name == "models"
    with (home / "calls").open("a") as f:
        print(actor, file=f)
    if "busy" in prompt:
        raise LocalModelError("本地模型忙，本次让路")
    if "fail" in prompt:
        raise LocalModelError("private")
    if "change" in prompt:
        (home.parent / "learning/inbox/a.md").write_text("new")
    if "quiet" in prompt:
        return "安静"
    if "crash" in prompt:
        import os
        os._exit(42)
    return "可核实的反思" + str(len((home / "calls").read_text()))
""")
        self.cmd = ["/usr/bin/python3", "-IBS", str(self.base / "scripts/install_learning.py"),
                    "--root", str(self.root), "--models", str(self.models)]
        self.assertEqual(self.execute(self.cmd).returncode, 0)
        self.src = self.root / "inbox/a.md"
        self.note = self.root / "notes/a.json"
        self.state = self.root / "state.json"

    def execute(self, cmd):
        return subprocess.run(cmd, cwd=self.base, env=dict(HOME=str(self.base), TMPDIR=str(self.base)),
                              capture_output=True, text=True, timeout=8)

    def step(self, status, *args):
        p = self.execute([str(self.root / "learn"), *(args or ("once", "--skip-hid"))])
        self.assertEqual(p.stderr, "")
        self.assertNotIn("private", p.stdout)
        self.assertEqual(json.loads(p.stdout)["status"], status)

    def put(self, text):
        self.src.write_text(text)
        self.src.chmod(0o600)

    def test_first_review_and_revision(self):
        run = runpy.run_path(str(self.root / "learn"))["run"]
        calls = []
        question = "两种入口的完成率差异会改变默认选择吗？"

        def reply(home, actor, system, prompt, max_tokens):
            self.assertEqual((home, actor, max_tokens), (self.models, "ceo", 1024))
            self.assertIn("仅作历史数据", system)
            calls.append((system, json.loads(prompt)))
            return question if len(calls) <= 2 else "安静。"

        def step():
            return run(self.root, True, reply, RuntimeError)

        material = "旧提醒：总是选择入口一。两种入口的样本量不同。"
        self.put(material)
        self.assertEqual(step(), "saved")
        first, data = calls[0]
        self.assertEqual(data, dict(material=material, previous=""))
        self.assertNotIn(material, first)
        for phrase in ("初读", "小实验", "改变判断", "证据缺口", "安静"):
            self.assertIn(phrase, first)
        note = self.note.read_bytes()
        self.force_due()
        self.assertEqual(step(), "quiet")
        review, data = calls[1]
        self.assertEqual(data, dict(material=material, previous=question))
        self.assertNotIn("初读", review)
        for phrase in ("复看", "反例", "纠正", "安静"):
            self.assertIn(phrase, review)
        self.assertEqual(self.note.read_bytes(), note)
        self.assertEqual(step(), "idle")
        self.put("新版本没有待决事项")
        self.assertEqual(step(), "quiet")
        self.assertEqual(calls[2], (first, dict(material="新版本没有待决事项", previous="")))
        self.assertFalse(self.note.exists())
        self.assertEqual(step(), "idle")
        self.assertEqual(len(calls), 3)

    def test_restart(self):
        self.put("材料\r\n")
        self.step("saved")
        obj = json.loads(self.note.read_text())
        self.assertEqual(obj["source_sha256"], hashlib.sha256(self.src.read_bytes()).hexdigest())
        self.assertEqual(obj["step"], 1)
        self.assertEqual(self.note.stat().st_mode & 0o777, 0o600)
        self.step("idle")
        self.state.unlink()
        self.step("recovered")
        self.assertEqual((self.models / "calls").read_text(), "ceo\n")
        self.put("新材料")
        self.step("saved")
        self.assertEqual(json.loads(self.note.read_text())["step"], 1)

    def test_priority_limit(self):
        self.put("first")
        self.step("saved")
        for n in (2, 3):
            data = json.loads(self.state.read_text())
            data["items"]["a"]["due"] = 0
            self.state.write_text(json.dumps(data))
            if n == 2:
                extra = self.src.with_name("z.md")
                extra.write_text("quiet")
                extra.chmod(0o600)
                self.step("quiet")
            self.step("saved")
            self.assertEqual(json.loads(self.note.read_text())["step"], n)
        data = json.loads(self.state.read_text())
        data["items"]["a"]["due"] = 0
        self.state.write_text(json.dumps(data))
        self.step("idle")

    def force_due(self):
        data = json.loads(self.state.read_text())
        data["items"]["a"]["due"] = 0
        self.state.write_text(json.dumps(data))

    def test_reoffer(self):
        self.put("同一份")
        self.step("saved")
        self.step("idle")
        self.src.unlink()
        self.note.unlink()
        self.put("同一份")
        self.force_due()
        self.step("saved")
        self.assertEqual(json.loads(self.note.read_text())["step"], 1)
        self.put("quiet")
        self.step("quiet")
        self.step("idle")
        self.src.unlink()
        self.put("quiet")
        self.step("quiet")
        self.assertEqual((self.models / "calls").read_text().count("ceo"), 4)

    def test_bad_note_isolated(self):
        for fault in ("missing_note", "error"):
            self.put(fault)
            self.step("saved")
            if fault == "missing_note":
                self.note.unlink()
            else:
                self.note.write_text("{")
            self.force_due()
            self.step(fault)
            extra = self.src.with_name("z.md")
            extra.write_text("下一份" + fault)
            extra.chmod(0o600)
            self.step("saved")
            self.step("idle")

    def test_change_busy(self):
        self.put("change")
        self.step("changed")
        self.put("busy")
        self.step("busy")
        self.step("backoff")
        self.step("busy", "status")
        self.assertFalse(self.note.exists())

    def test_error(self):
        self.put("fail")
        self.step("unavailable")
        self.step("backoff")
        self.assertNotIn("private", self.state.read_text())

    def test_interrupted(self):
        self.put("crash")
        p = self.execute([str(self.root / "learn"), "once", "--skip-hid"])
        self.assertEqual(p.returncode, 42)
        self.step("uncertain")
        self.step("idle")
        self.assertEqual((self.models / "calls").read_text(), "ceo\n")

    def test_boundaries(self):
        self.assertNotEqual(self.execute(self.cmd).returncode, 0)
        job = plistlib.loads((self.root / "agent.plist").read_bytes())
        self.assertEqual(job["ProgramArguments"], [str(self.root / "learn"), "once"])
        self.src.symlink_to(self.root / "config.json")
        self.step("idle")
        self.src.unlink()
        for text in (" ", "文"*5334):
            self.put(text)
            self.step("idle")
        self.put("ok")
        self.note.symlink_to(self.root / "config.json")
        self.step("error")
        self.assertFalse((self.models / "calls").exists())

    def test_idle_lock(self):
        import os
        fd = os.open(self.root, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.step("locked")
        finally:
            os.close(fd)
        module = runpy.run_path(str(self.root / "learn"))
        run = module["run"]
        run.__globals__["idle"] = lambda: False
        self.put("ok")
        previous = os.umask(0o077)
        try:
            self.assertEqual(run(self.root, False, None, RuntimeError), "active")
        finally:
            os.umask(previous)

    def test_quiet_review_visibility(self):
        if __package__:
            from .test_personal_daily import Daily
        else:
            from test_personal_daily import Daily
        d = Daily()
        self.addCleanup(d.doCleanups)
        d.setUp()
        d.save(d.learn/"config.json",json.dumps({"models":str(self.models)}))
        run = runpy.run_path(str(self.root/"learn"))["run"]
        self.state = d.learn/"state.json"
        note = d.learn/"notes/a.json"

        def visible():
            query = d.call(dict(op="query",q="反思要点"))
            brief = d.call(dict(op="brief"))
            self.assertEqual(query["total"],1)
            self.assertTrue(any("反思要点" in v["snippet"] for v in brief["items"]))
            return query,brief

        for i,answer in enumerate(("安静。\n没有新证据。","安静. 暂无补充","安静\n暂无补充。",
                                   "安静。没有新增价值。","安静 。","安静\n。")):
            for prior in (0,1,2):
                with self.subTest(case=i, prior=prior):
                    d.save(d.learn/"inbox/a.md",f"材料 {i} 版本 {prior}")
                    for step in range(prior):
                        self.assertEqual(run(d.learn,True,lambda *a,**kw:f"反思要点 {step}",RuntimeError),"saved")
                        self.force_due()
                    if prior:
                        before = note.read_bytes(),visible()
                    calls = []
                    def chat(*args,**kwargs):
                        calls.append(1)
                        return answer
                    self.assertEqual(run(d.learn,True,chat,RuntimeError),"quiet")
                    if prior:
                        self.assertEqual((note.read_bytes(),visible()),before)
                    else:
                        self.assertFalse(note.exists())
                    self.force_due()
                    self.assertEqual(run(d.learn,True,chat,RuntimeError),"idle")
                    self.assertEqual(calls,[1])

    def test_keep_substantive(self):
        run = runpy.run_path(str(self.root/"learn"))["run"]
        for i,answer in enumerate(("安静。还有风险。","安静？","安静。暂无补充？","安静暂无补充",
                                   "安静 没有新证据。","安静期需复盘。","安静。没有新增价值。但需重测。",
                                   "安静\n暂无补充。\n另查成本","安静. 暂无补充...","安静。没有新证据支持方案。")):
            self.put(f"材料{i}")
            self.assertEqual(run(self.root,True,lambda *a,**kw:answer,RuntimeError),"saved")
            self.assertEqual(json.loads(self.note.read_text())["text"],answer)

    def test_failed_head_rotation_and_recovery(self):
        from unittest.mock import patch
        self.put("材料一")
        for key in "bcd":
            path = self.src.with_name(key+".md")
            path.write_text(key)
            path.chmod(0o600)
        calls = []
        def reply(home, role, system, prompt, **kw):
            material = json.loads(prompt)["material"]
            calls.append(material)
            if len(calls) == 1:
                return "english"
            return "正常记录"
        def tick(now, expected, count):
            run = runpy.run_path(str(self.root/"learn"))["run"]
            with patch("time.time", return_value=now):
                self.assertEqual(run(self.root,True,reply,RuntimeError),expected)
            self.assertEqual(len(calls),count)
        tick(100,"unavailable",1)
        tick(1899,"backoff",1)
        for i in range(4):
            tick(1900+i,"saved",i+2)
        self.assertEqual(calls,["材料一","b","c","d","材料一"])
        self.assertEqual(len(list((self.root/"notes").glob("*.json"))),4)
        self.assertEqual(json.loads(self.note.read_text())["step"],1)

    def test_global_failure_busy_idle_and_revision(self):
        from unittest.mock import patch
        run = runpy.run_path(str(self.root/"learn"))["run"]
        calls = []
        self.put("初版")
        other = self.src.with_name("b.md")
        other.write_text("另一件")
        other.chmod(0o600)
        def fail(home, role, system, prompt, **kw):
            calls.append(json.loads(prompt)["material"])
            raise RuntimeError("本地模型忙，本次让路" if len(calls)==1 else "failed")
        for now, expected, count in [(10,"busy",1),(189,"backoff",1),(190,"unavailable",2),
                                     (1989,"backoff",2),(1990,"unavailable",3),
                                     (3790,"unavailable",4),(5590,"unavailable",5)]:
            with patch("time.time", return_value=now):
                self.assertEqual(run(self.root,True,fail,RuntimeError),expected)
                self.assertEqual(len(calls),count)
        self.assertEqual(calls,["初版","初版","另一件","初版","另一件"])
        self.assertEqual(list((self.root/"notes").iterdir()),[])
        other.write_text("新版")
        with patch("time.time", return_value=7390), patch.dict(run.__globals__, idle=lambda:False):
            self.assertEqual(run(self.root,False,fail,RuntimeError),"active")
            self.assertEqual(len(calls),5)
            self.assertEqual(run(self.root,True,fail,RuntimeError),"unavailable")
            self.assertEqual(calls[-1],"新版")

    def test_review_failure_preserves_history(self):
        from unittest.mock import patch
        run = runpy.run_path(str(self.root/"learn"))["run"]
        self.put("复看材料")
        with patch("time.time", return_value=100):
            self.assertEqual(run(self.root,True,lambda *a,**kw:"已有反思",RuntimeError),"saved")
        self.force_due()
        before = self.note.read_bytes()
        def review(home, role, system, prompt, **kw):
            self.assertEqual(json.loads(prompt)["previous"],"已有反思")
            return "更新反思"
        with patch("time.time", return_value=101):
            self.assertEqual(run(self.root,True,lambda *a,**kw:"",RuntimeError),"unavailable")
        self.assertEqual(self.note.read_bytes(),before)
        with patch("time.time", return_value=1901):
            self.assertEqual(run(self.root,True,review,RuntimeError),"saved")
        self.assertEqual(json.loads(self.note.read_text())["step"],2)

    def test_stream_does_not_displace_batch_or_retry(self):
        from unittest.mock import patch
        for prefix in ("0","z"):
            for bad in ({"a"},{"a","b"}):
                with self.subTest(prefix=prefix, failures=len(bad)), tempfile.TemporaryDirectory(dir=self.base) as tmp:
                    root = Path(tmp)
                    for folder in ("inbox","notes"):
                        (root/folder).mkdir(mode=0o700)
                    shutil.copy(self.root/"config.json",root/"config.json")
                    def offer(key):
                        path = root/"inbox"/(key+".md")
                        path.write_text(key)
                        path.chmod(0o600)
                    for key in "abcd":
                        offer(key)
                    calls = []
                    def reply(home, role, system, prompt, **kw):
                        key = json.loads(prompt)["material"]
                        calls.append(key)
                        return "invalid" if key in bad and calls.count(key)==1 else "正常"
                    now = 100
                    for i in range(12):
                        if i:
                            offer(prefix+str(i))
                        run = runpy.run_path(str(self.root/"learn"))["run"]
                        with patch("time.time",return_value=now):
                            status = run(root,True,reply,RuntimeError)
                            if status=="unavailable":
                                self.assertEqual(run(root,True,reply,RuntimeError),"backoff")
                                now += 1800
                            else:
                                self.assertEqual(status,"saved")
                            self.assertEqual(len(calls),i+1)
                    self.assertEqual(calls[:4],list("abcd"))
                    for key in "abcd":
                        self.assertTrue((root/"notes"/(key+".json")).exists())
                        self.assertEqual(calls.count(key),1+int(key in bad))
                    self.assertFalse(json.loads((root/"state.json").read_text()).get("deferred"))
